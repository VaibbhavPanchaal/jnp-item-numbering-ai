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
from app.schemas import EscalationCreateRequest, EscalationResolveRequest, TypeCodeRequest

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
