from __future__ import annotations

import json

from fastapi import APIRouter, HTTPException, Query, Request

from app.db import new_uuid, utc_now_iso, write_tx
from app.models.jnp_code import (
    InvalidJnpCodeError,
    SequenceExhaustedError,
    normalize_type_code,
    parse_jnp_code,
    preview_next_code,
    validate_master_group,
)
from app.schemas import EscalationCreateRequest, EscalationResolveRequest, FunctionalConceptRequest, TypeCodeRequest
from app.services.similarity_service import infer_official_pair_for_row, load_functional_concepts, load_nonmanual_map

router = APIRouter(prefix="/api", tags=["taxonomy"])


@router.get("/taxonomy")
def get_taxonomy(request: Request):
    conn = request.app.state.ctx.conn
    masters = conn.execute("SELECT code, name, color_hex, has_subcategories FROM master_categories ORDER BY code").fetchall()
    subs = conn.execute("SELECT master_code, group_code, name FROM sub_categories ORDER BY master_code, group_code").fetchall()
    counts = conn.execute(
        """SELECT master_code, group_code, COUNT(*) AS cnt
           FROM items WHERE record_status='ACTIVE' AND deleted_at IS NULL
             AND master_code IS NOT NULL AND group_code IS NOT NULL
           GROUP BY master_code, group_code"""
    ).fetchall()
    cnt_map = {(r["master_code"], r["group_code"]): int(r["cnt"]) for r in counts}
    sub_map: dict[str, list[dict]] = {}
    for s in subs:
        sub_map.setdefault(s["master_code"], []).append({
            "master_code": s["master_code"],
            "group_code": s["group_code"],
            "name": s["name"],
            "item_count": cnt_map.get((s["master_code"], s["group_code"]), 0),
        })
    ext_map = [
        dict(r) for r in conn.execute("SELECT * FROM nonmanual_group_map ORDER BY legacy_prefix").fetchall()
    ]
    return {
        "masters": [
            {
                "code": m["code"],
                "name": m["name"],
                "color_hex": m["color_hex"],
                "has_subcategories": bool(m["has_subcategories"]),
                "groups": sub_map.get(m["code"], []),
            }
            for m in masters
        ],
        "nonmanual_suggestions": ext_map,
    }


@router.get("/taxonomy/preview-code")
def preview_code(
    request: Request,
    mt: str = Query(..., min_length=2, max_length=2),
    gr: str = Query(..., min_length=2, max_length=2),
    tp: str = Query(..., min_length=1, max_length=6),
    spec: str = Query(default="000", max_length=16),
):
    conn = request.app.state.ctx.conn
    try:
        return preview_next_code(conn, mt, gr, tp, spec)
    except (InvalidJnpCodeError, SequenceExhaustedError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/taxonomy/decode")
def decode_code(code: str = Query(..., min_length=1)):
    try:
        p = parse_jnp_code(code)
        return {
            "code": p.code,
            "master_code": p.master_code,
            "group_code": p.group_code,
            "type_code": p.type_code,
            "spec_code": p.spec_code,
            "run_no": p.run_no,
            "is_official_manual": p.is_official_manual,
            "master_name": p.master_name,
            "group_name": p.group_name,
            "suggested_master": p.suggested_master,
            "suggested_group": p.suggested_group,
            "note": p.note,
        }
    except InvalidJnpCodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/taxonomy/types")
def list_types(request: Request, mt: str | None = None, gr: str | None = None):
    conn = request.app.state.ctx.conn
    if mt and gr:
        rows = conn.execute(
            "SELECT * FROM type_codes WHERE master_code=? AND group_code=? ORDER BY type_code",
            (mt.upper(), gr.upper()),
        ).fetchall()
    elif mt:
        rows = conn.execute(
            "SELECT * FROM type_codes WHERE master_code=? ORDER BY group_code, type_code",
            (mt.upper(),),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM type_codes ORDER BY master_code, group_code, type_code").fetchall()
    return [
        {
            "master_code": r["master_code"],
            "group_code": r["group_code"],
            "type_code": r["type_code"],
            "type_name": r["type_name"],
            "synonyms": json.loads(r["synonyms_json"] or "[]"),
            "updated_at": r["updated_at"],
        }
        for r in rows
    ]


@router.post("/taxonomy/types")
def upsert_type_code(request: Request, body: TypeCodeRequest):
    conn = request.app.state.ctx.conn
    mt = body.master_code.upper().strip()
    gr = body.group_code.upper().strip()
    tp = normalize_type_code(body.type_code)
    try:
        validate_master_group(mt, gr)
    except InvalidJnpCodeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    now = utc_now_iso()
    syns = sorted({s.strip().upper() for s in body.synonyms if s.strip()})
    with write_tx(conn):
        conn.execute(
            """INSERT INTO type_codes(master_code, group_code, type_code, type_name, synonyms_json, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(master_code, group_code, type_code) DO UPDATE SET
               type_name=excluded.type_name, synonyms_json=excluded.synonyms_json, updated_at=excluded.updated_at""",
            (mt, gr, tp, body.type_name.strip().upper(), json.dumps(syns), now),
        )
    return {"master_code": mt, "group_code": gr, "type_code": tp, "type_name": body.type_name.strip().upper(), "synonyms": syns, "updated_at": now}


@router.get("/escalations")
def list_escalations(request: Request, status: str = "OPEN"):
    conn = request.app.state.ctx.conn
    rows = conn.execute(
        "SELECT * FROM escalation_queue WHERE status=? AND deleted_at IS NULL ORDER BY updated_at DESC",
        (status.upper(),),
    ).fetchall()
    return [dict(r) for r in rows]


@router.post("/escalations")
def create_escalation(request: Request, body: EscalationCreateRequest):
    st = request.app.state.ctx
    eid = new_uuid()
    now = utc_now_iso()
    with write_tx(st.conn):
        st.conn.execute(
            """INSERT INTO escalation_queue(
                id, query_text, raw_name, suggested_master, suggested_group,
                reason, status, operator_name, origin_pc_id, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, 'OPEN', ?, ?, ?)""",
            (
                eid,
                body.query_text,
                body.raw_name,
                body.suggested_master.upper() if body.suggested_master else None,
                body.suggested_group.upper() if body.suggested_group else None,
                body.reason,
                st.device_config["operator_name"],
                st.device_config["origin_pc_id"],
                now,
            ),
        )
    return {"id": eid, "status": "OPEN", "updated_at": now}


@router.post("/escalations/{escalation_id}/resolve")
def resolve_escalation(request: Request, escalation_id: str, body: EscalationResolveRequest):
    conn = request.app.state.ctx.conn
    row = conn.execute("SELECT id FROM escalation_queue WHERE id=?", (escalation_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Escalation not found.")
    with write_tx(conn):
        conn.execute(
            "UPDATE escalation_queue SET status=?, resolved_item_id=?, updated_at=? WHERE id=?",
            (body.status, body.resolved_item_id, utc_now_iso(), escalation_id),
        )
    return {"id": escalation_id, "status": body.status}


@router.get("/taxonomy/facets")
def get_taxonomy_facets(
    request: Request,
    record_status: str = "ACTIVE",
    parent_group_erp: str | None = None,
):
    """Return live cascading counts for BOTH Official Manual v1.0 & Real ERP hierarchies."""
    conn = request.app.state.ctx.conn
    where = "deleted_at IS NULL"
    params: list = []
    if record_status and record_status != "ALL":
        where += " AND record_status = ?"
        params.append(record_status.upper())

    nonmanual_map = load_nonmanual_map(conn)
    rows = conn.execute(
        f"""SELECT master_code, group_code, legacy_part_no, item_group_erp, parent_group_erp,
                   item_type_erp, swapped_short_flag, dup_cluster_id, needs_erp_export,
                   is_placeholder, needs_rename_note,
                   EXISTS(SELECT 1 FROM item_images im WHERE im.item_id = items.id AND im.deleted_at IS NULL) AS has_photo
            FROM items WHERE {where}""",
        params,
    ).fetchall()

    master_official: dict[str, int] = {}
    master_suggested: dict[str, int] = {}
    group_official: dict[tuple[str, str], int] = {}
    group_suggested: dict[tuple[str, str], int] = {}
    parent_counts: dict[str, int] = {}
    item_group_counts: dict[tuple[str, str], int] = {}
    item_type_counts: dict[str, int] = {}
    flags = {"has_photo": 0, "swapped": 0, "duplicates": 0, "needs_export": 0, "placeholders": 0, "needs_rename": 0}

    pg_filter = parent_group_erp.upper().strip() if parent_group_erp else None
    for r in rows:
        inf_mt, inf_gr, src = infer_official_pair_for_row(r, nonmanual_map)
        if inf_mt:
            if src == "OFFICIAL":
                master_official[inf_mt] = master_official.get(inf_mt, 0) + 1
                if inf_gr:
                    group_official[(inf_mt, inf_gr)] = group_official.get((inf_mt, inf_gr), 0) + 1
            elif src == "SUGGESTED":
                master_suggested[inf_mt] = master_suggested.get(inf_mt, 0) + 1
                if inf_gr:
                    group_suggested[(inf_mt, inf_gr)] = group_suggested.get((inf_mt, inf_gr), 0) + 1

        pg = (r["parent_group_erp"] or "").strip().upper() or "__NONE__"
        parent_counts[pg] = parent_counts.get(pg, 0) + 1

        ig = (r["item_group_erp"] or "").strip().upper()
        if ig:
            if not pg_filter or pg == pg_filter:
                item_group_counts[(ig, pg)] = item_group_counts.get((ig, pg), 0) + 1

        it = (r["item_type_erp"] or "").strip().upper() or "__NONE__"
        item_type_counts[it] = item_type_counts.get(it, 0) + 1

        if r["has_photo"]:
            flags["has_photo"] += 1
        if r["swapped_short_flag"]:
            flags["swapped"] += 1
        if r["dup_cluster_id"]:
            flags["duplicates"] += 1
        if r["needs_erp_export"]:
            flags["needs_export"] += 1
        if r["is_placeholder"]:
            flags["placeholders"] += 1
        if r["needs_rename_note"]:
            flags["needs_rename"] += 1

    masters_db = conn.execute("SELECT code, name, color_hex, has_subcategories FROM master_categories ORDER BY code").fetchall()
    subs_db = conn.execute("SELECT master_code, group_code, name FROM sub_categories ORDER BY master_code, group_code").fetchall()
    sub_by_mt: dict[str, list[dict]] = {}
    for s in subs_db:
        key = (s["master_code"], s["group_code"])
        off = group_official.get(key, 0)
        sug = group_suggested.get(key, 0)
        sub_by_mt.setdefault(s["master_code"], []).append({
            "master_code": s["master_code"],
            "group_code": s["group_code"],
            "name": s["name"],
            "official_count": off,
            "suggested_count": sug,
            "total_count": off + sug,
        })

    # Collapse ERP item_groups across parents if same name appears under multiple parents
    ig_totals: dict[str, dict] = {}
    for (ig, pg), cnt in item_group_counts.items():
        if ig not in ig_totals:
            inf_mt, inf_gr, src = infer_official_pair_for_row(
                {"master_code": None, "group_code": None, "legacy_part_no": None, "item_group_erp": ig},
                nonmanual_map,
            )
            ig_totals[ig] = {
                "name": ig,
                "parent_groups": set(),
                "item_count": 0,
                "suggested_master": inf_mt if src == "SUGGESTED" else None,
                "suggested_group": inf_gr if src == "SUGGESTED" else None,
            }
        ig_totals[ig]["item_count"] += cnt
        ig_totals[ig]["parent_groups"].add("" if pg == "__NONE__" else pg)

    item_groups_out = [
        {
            "name": v["name"],
            "parent_group": ", ".join(sorted(p for p in v["parent_groups"] if p)) or "(No Parent Group)",
            "item_count": v["item_count"],
            "suggested_master": v["suggested_master"],
            "suggested_group": v["suggested_group"],
        }
        for v in sorted(ig_totals.values(), key=lambda x: (-x["item_count"], x["name"]))
    ]

    parent_groups_out = [
        {
            "value": k,
            "label": "(No Parent Group)" if k == "__NONE__" else k,
            "item_count": v,
        }
        for k, v in sorted(parent_counts.items(), key=lambda kv: (kv[0] == "__NONE__", -kv[1], kv[0]))
    ]

    item_types_out = [
        {
            "value": k,
            "label": "(No Item Type)" if k == "__NONE__" else k,
            "item_count": v,
        }
        for k, v in sorted(item_type_counts.items(), key=lambda kv: (kv[0] == "__NONE__", -kv[1], kv[0]))
    ]

    return {
        "masters": [
            {
                "code": m["code"],
                "name": m["name"],
                "color_hex": m["color_hex"],
                "has_subcategories": bool(m["has_subcategories"]),
                "official_count": master_official.get(m["code"], 0),
                "suggested_count": master_suggested.get(m["code"], 0),
                "total_count": master_official.get(m["code"], 0) + master_suggested.get(m["code"], 0),
                "groups": sub_by_mt.get(m["code"], []),
            }
            for m in masters_db
        ],
        "parent_groups": parent_groups_out,
        "item_groups": item_groups_out,
        "item_types": item_types_out,
        "flags": flags,
    }


@router.get("/taxonomy/concepts")
def list_concepts(request: Request):
    return load_functional_concepts(request.app.state.ctx.conn)


@router.post("/taxonomy/concepts")
def upsert_concept(request: Request, body: FunctionalConceptRequest):
    conn = request.app.state.ctx.conn
    code = "".join(ch for ch in body.concept_code.upper().strip() if ch.isalnum() or ch == "_")
    if len(code) < 2:
        raise HTTPException(status_code=400, detail="Concept code must be at least 2 alphanumeric characters.")
    terms = sorted({t.strip().upper() for t in body.terms if t.strip()})
    if not terms:
        raise HTTPException(status_code=400, detail="Provide at least one matching term or phrase.")
    now = utc_now_iso()
    with write_tx(conn):
        conn.execute(
            """INSERT INTO functional_concepts(concept_code, label, terms_json, category_hint, caution_note, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(concept_code) DO UPDATE SET
               label=excluded.label, terms_json=excluded.terms_json,
               category_hint=excluded.category_hint, caution_note=excluded.caution_note, updated_at=excluded.updated_at""",
            (code, body.label.strip(), json.dumps(terms), body.category_hint.strip(), body.caution_note.strip(), now),
        )
    return {
        "concept_code": code,
        "label": body.label.strip(),
        "terms": terms,
        "category_hint": body.category_hint.strip(),
        "caution_note": body.caution_note.strip(),
        "updated_at": now,
    }
