from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Body, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse

from app.db import new_uuid, upsert_item_fts, utc_now_iso, write_tx
from app.models.jnp_code import (
    InvalidJnpCodeError,
    SequenceExhaustedError,
    allocate_next_code,
    allocate_next_eq_code,
    classify_raw_part_no,
    normalize_for_match,
    parse_jnp_code,
    preview_next_code,
    standardize_item_name,
)
from app.schemas import (
    AddAliasRequest,
    AssignCodeRequest,
    BackfillCommitRequest,
    DismissPairRequest,
    ErpChecklistUpdateRequest,
    ItemCreateRequest,
    ItemUpdateRequest,
    MarkErpAddedRequest,
    MergeItemsRequest,
    SimilarityCheckRequest,
)
from app.services.erp_import_service import rule_suggest_for_item
from app.services.onnx_embedder import (
    delete_image_vector,
    pack_vec_b64_f16,
    upsert_image_vector,
    upsert_text_vector,
)
from app.services.search_service import row_to_item_dict, rows_to_item_dicts
from app.services.similarity_service import (
    dismiss_similarity_pair,
    find_similar_items,
    infer_official_pair_for_row,
    load_nonmanual_map,
    scan_similar_clusters,
)
from app.services.storage import InvalidUploadError, safe_resolve_under, save_item_image

router = APIRouter(prefix="/api", tags=["items"])


def _maybe_register_type_code(
    conn: sqlite3.Connection, mt: str, gr: str, tp: str, type_name: str | None, fallback_name: str, now: str
) -> None:
    if not type_name and not fallback_name:
        return
    label = (type_name or fallback_name.split(" ")[0] or tp).strip().upper()[:48]
    conn.execute(
        """INSERT OR IGNORE INTO type_codes(master_code, group_code, type_code, type_name, synonyms_json, updated_at)
           VALUES (?, ?, ?, ?, '[]', ?)""",
        (mt, gr, tp, label, now),
    )


@router.get("/items")
def list_items(
    request: Request,
    queue: str | None = None,
    master_code: str | None = None,
    group_code: str | None = None,
    parent_group_erp: str | None = None,
    item_group_erp: str | None = None,
    item_type_erp: str | None = None,
    taxonomy_mode: str = "include_suggested",
    part_no_status: str | None = None,
    numbering_scheme: str | None = None,
    record_status: str = "ACTIVE",
    needs_erp_export: bool | None = None,
    has_photo: bool | None = None,
    swapped: bool | None = None,
    is_dup: bool | None = None,
    is_placeholder: bool | None = None,
    needs_rename: bool | None = None,
    q: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    conn = request.app.state.ctx.conn
    clauses: list[str] = ["deleted_at IS NULL"]
    params: list[Any] = []

    if queue == "unassigned":
        clauses.append("record_status='ACTIVE' AND part_no_status='UNASSIGNED'")
    elif queue == "nonmanual":
        clauses.append("record_status='ACTIVE' AND part_no_status='NONMANUAL_11'")
    elif queue == "legacy":
        clauses.append("record_status='ACTIVE' AND part_no_status IN ('LEGACY_NONSTD', 'OEM_ONLY')")
    elif queue == "swapped":
        clauses.append("record_status='ACTIVE' AND swapped_short_flag=1")
    elif queue == "dups":
        clauses.append("record_status='ACTIVE' AND dup_cluster_id IS NOT NULL")
    elif queue == "conflicts":
        clauses.append("record_status='ACTIVE' AND part_no_status='SYNC_CONFLICT'")
    elif queue == "placeholders":
        clauses.append("is_placeholder=1")
    elif queue == "rename":
        clauses.append("record_status='ACTIVE' AND needs_rename_note=1")
    else:
        if record_status and record_status != "ALL":
            clauses.append("record_status = ?")
            params.append(record_status.upper())
        if part_no_status:
            clauses.append("part_no_status = ?")
            params.append(part_no_status.upper())
    if numbering_scheme:
        clauses.append("numbering_scheme = ?")
        params.append(numbering_scheme.upper().strip())

    if parent_group_erp:
        if parent_group_erp == "__NONE__":
            clauses.append("(parent_group_erp IS NULL OR trim(parent_group_erp) = '')")
        else:
            clauses.append("upper(parent_group_erp) = ?")
            params.append(parent_group_erp.upper().strip())
    if item_group_erp:
        clauses.append("upper(item_group_erp) = ?")
        params.append(item_group_erp.upper().strip())
    if item_type_erp:
        if item_type_erp == "__NONE__":
            clauses.append("(item_type_erp IS NULL OR trim(item_type_erp) = '')")
        else:
            clauses.append("upper(item_type_erp) = ?")
            params.append(item_type_erp.upper().strip())

    if needs_erp_export is not None:
        clauses.append("needs_erp_export = ?")
        params.append(1 if needs_erp_export else 0)
    if has_photo is True:
        clauses.append("EXISTS (SELECT 1 FROM item_images im WHERE im.item_id = items.id AND im.deleted_at IS NULL)")
    elif has_photo is False:
        clauses.append("NOT EXISTS (SELECT 1 FROM item_images im WHERE im.item_id = items.id AND im.deleted_at IS NULL)")
    if swapped is True:
        clauses.append("swapped_short_flag = 1")
    if is_dup is True:
        clauses.append("dup_cluster_id IS NOT NULL")
    if is_placeholder is True:
        clauses.append("is_placeholder = 1")
    if needs_rename is True:
        clauses.append("needs_rename_note = 1")

    # Multi-token AND search across all item identifiers, ERP hierarchy, brand, and aliases
    if q and q.strip():
        tokens = [t.strip().upper() for t in q.strip().split() if t.strip()]
        for tok in tokens[:6]:
            like = f"%{tok}%"
            clauses.append(
                """(upper(name) LIKE ? OR upper(standardized_name) LIKE ? OR upper(normalized_name) LIKE ?
                    OR upper(COALESCE(short_name,'')) LIKE ? OR COALESCE(part_no,'') LIKE ?
                    OR upper(COALESCE(legacy_part_no,'')) LIKE ? OR upper(COALESCE(oem_part_no,'')) LIKE ?
                    OR erp_id = ? OR upper(COALESCE(hsn_code,'')) LIKE ? OR upper(COALESCE(brand,'')) LIKE ?
                    OR upper(COALESCE(item_group_erp,'')) LIKE ? OR upper(COALESCE(parent_group_erp,'')) LIKE ?
                    OR upper(COALESCE(item_type_erp,'')) LIKE ?
                    OR EXISTS (SELECT 1 FROM item_aliases al WHERE al.item_id = items.id AND al.deleted_at IS NULL AND upper(al.alias) LIKE ?))"""
            )
            params.extend([like, like, like, like, like, like, like, tok, like, like, like, like, like, like])

    nonmanual_map = load_nonmanual_map(conn)
    mt_f = master_code.upper().strip() if master_code else None
    gr_f = group_code.upper().strip() if group_code else None
    use_suggested = taxonomy_mode != "official"

    if (mt_f or gr_f) and not use_suggested:
        if mt_f:
            clauses.append("master_code = ?")
            params.append(mt_f)
        if gr_f:
            clauses.append("group_code = ?")
            params.append(gr_f)
        where_sql = " WHERE " + " AND ".join(clauses)
        total = int(conn.execute(f"SELECT COUNT(*) FROM items{where_sql}", params).fetchone()[0])
        rows = conn.execute(
            f"SELECT * FROM items{where_sql} ORDER BY COALESCE(dup_cluster_id, ''), name LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
    elif mt_f or gr_f:
        # include_suggested mode (default): Official matches + ERP/non-manual suggested unnumbered items
        where_sql = " WHERE " + " AND ".join(clauses)
        cand_rows = conn.execute(
            f"SELECT * FROM items{where_sql} ORDER BY (master_code IS NOT NULL) DESC, COALESCE(dup_cluster_id, ''), name",
            params,
        ).fetchall()
        matched_rows: list[sqlite3.Row] = []
        for r in cand_rows:
            inf_mt, inf_gr, _ = infer_official_pair_for_row(r, nonmanual_map)
            if mt_f and inf_mt != mt_f:
                continue
            if gr_f and inf_gr != gr_f:
                continue
            matched_rows.append(r)
        total = len(matched_rows)
        rows = matched_rows[offset : offset + limit]
    else:
        where_sql = " WHERE " + " AND ".join(clauses)
        total = int(conn.execute(f"SELECT COUNT(*) FROM items{where_sql}", params).fetchone()[0])
        rows = conn.execute(
            f"SELECT * FROM items{where_sql} ORDER BY COALESCE(dup_cluster_id, ''), name LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()

    items_out = rows_to_item_dicts(conn, rows, include_images=True)
    cluster_ids = sorted({str(r["dup_cluster_id"]) for r in rows if r["dup_cluster_id"]})
    cluster_map: dict[str, dict[str, Any]] = {}
    if cluster_ids:
        ph = ",".join("?" for _ in cluster_ids)
        for cr in conn.execute(
            f"SELECT id, cluster_type, reason FROM duplicate_clusters WHERE id IN ({ph})",
            cluster_ids,
        ).fetchall():
            cluster_map[str(cr["id"])] = {"cluster_type": cr["cluster_type"] or "EXACT", "reason": cr["reason"] or ""}
    for r, d in zip(rows, items_out):
        inf_mt, inf_gr, src = infer_official_pair_for_row(r, nonmanual_map)
        d["match_source"] = src
        d["suggested_master"] = inf_mt
        d["suggested_group"] = inf_gr
        if r["dup_cluster_id"] and str(r["dup_cluster_id"]) in cluster_map:
            cm = cluster_map[str(r["dup_cluster_id"])]
            d["dup_cluster_type"] = cm["cluster_type"]
            d["dup_cluster_reason"] = cm["reason"]

    # Compute suggested unnumbered count when in strict official mode so UI can offer 1-click switch
    suggested_extra = 0
    if (mt_f or gr_f) and not use_suggested:
        base_clauses = [c for c in clauses if c not in ("master_code = ?", "group_code = ?")]
        # Simple count of active items with master_code IS NULL matching suggested pair
        extra_rows = conn.execute(
            "SELECT master_code, group_code, legacy_part_no, item_group_erp FROM items WHERE deleted_at IS NULL AND record_status='ACTIVE' AND master_code IS NULL"
        ).fetchall()
        for er in extra_rows:
            inf_mt, inf_gr, src = infer_official_pair_for_row(er, nonmanual_map)
            if src != "SUGGESTED":
                continue
            if mt_f and inf_mt != mt_f:
                continue
            if gr_f and inf_gr != gr_f:
                continue
            suggested_extra += 1

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "taxonomy_mode": taxonomy_mode,
        "suggested_unnumbered_count": suggested_extra,
        "items": items_out,
    }


@router.get("/items/{item_id}")
def get_item(request: Request, item_id: str):
    conn = request.app.state.ctx.conn
    row = conn.execute("SELECT * FROM items WHERE id = ? AND deleted_at IS NULL", (item_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Item not found.")
    data = row_to_item_dict(conn, row, include_images=True)
    history = [
        dict(h)
        for h in conn.execute(
            "SELECT * FROM item_code_history WHERE item_id = ? ORDER BY changed_at DESC",
            (item_id,),
        ).fetchall()
    ]
    data["code_history"] = history
    return data


@router.post("/items")
def create_item(request: Request, body: ItemCreateRequest):
    st = request.app.state.ctx
    if body.brand_override and not (body.override_reason or "").strip():
        raise HTTPException(status_code=400, detail="Rule 06 brand override requires a short reason.")
    if body.similarity_override and not (body.similarity_override_reason or "").strip():
        raise HTTPException(status_code=400, detail="Similarity override requires a short reason explaining why the item differs.")

    now = utc_now_iso()
    item_id = new_uuid()
    std_name = standardize_item_name(body.name)
    norm_name = normalize_for_match(body.name)

    is_eq12 = body.numbering_scheme == "EQ_12"
    try:
        with write_tx(st.conn):
            if is_eq12:
                code, mt, gr, tp, sp, rn = allocate_next_eq_code(
                    st.conn, body.group_code, body.eq_name_code or body.spec_code
                )
                part_status = "OFFICIAL_EQ_12"
                scheme = "EQ_12"
                # Respect A4: keep short_name blank unless explicitly entered by user
                short_val = body.short_name.upper().strip() if body.short_name and body.short_name.strip() else None
            else:
                code, mt, gr, tp, sp, rn = allocate_next_code(
                    st.conn, body.master_code, body.group_code, body.type_code, body.spec_code
                )
                _maybe_register_type_code(st.conn, mt, gr, tp, body.type_name, std_name, now)
                part_status = "OFFICIAL_11"
                scheme = "GENERAL_11"
                short_val = body.short_name.upper().strip() if body.short_name and body.short_name.strip() else None
            st.conn.execute(
                """INSERT INTO items(
                    id, erp_id, part_no, legacy_part_no, oem_part_no, short_name,
                    name, standardized_name, normalized_name,
                    master_code, group_code, type_code, spec_code, run_no,
                    tax_name, item_type_erp, item_group_erp, parent_group_erp,
                    primary_uom, alt_uoms_json, hsn_code, purchase_account,
                    brand, attributes_json, ai_caption,
                    record_status, part_no_status, numbering_scheme,
                    needs_erp_export, erp_sync_status, erp_checklist_json,
                    is_brand_override, curated_by_user,
                    part_no_assigned_at, origin_pc_id, updated_at, sync_version
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?, 1, ?, '{}', ?, 1, ?, ?, ?, 1)""",
                (
                    item_id,
                    body.erp_id.strip() if body.erp_id and body.erp_id.strip() else None,
                    code,
                    body.legacy_part_no or None,
                    body.oem_part_no.upper().strip() if body.oem_part_no else None,
                    short_val,
                    body.name.strip(),
                    std_name,
                    norm_name,
                    mt, gr, tp, sp, rn,
                    body.tax_name.strip() if body.tax_name and body.tax_name.strip() else None,
                    body.item_type_erp.strip() if body.item_type_erp and body.item_type_erp.strip() else None,
                    body.item_group_erp.strip() if body.item_group_erp and body.item_group_erp.strip() else None,
                    body.parent_group_erp.strip() if body.parent_group_erp and body.parent_group_erp.strip() else None,
                    body.primary_uom.upper().strip() if body.primary_uom else None,
                    json.dumps([u.upper().strip() for u in body.alt_uoms if u.strip()]),
                    body.hsn_code.strip() if body.hsn_code and body.hsn_code.strip() else None,
                    body.purchase_account.strip() if body.purchase_account and body.purchase_account.strip() else None,
                    body.brand.upper().strip() if body.brand else None,
                    json.dumps(body.attributes or {}),
                    body.ai_caption or None,
                    part_status,
                    scheme,
                    "PENDING_ADD" if not (body.erp_id and body.erp_id.strip()) else "PENDING_UPDATE",
                    1 if body.brand_override else 0,
                    now,
                    st.device_config["origin_pc_id"],
                    now,
                ),
            )
            for al in sorted({a.strip().upper() for a in body.aliases if a.strip()}):
                st.conn.execute(
                    "INSERT INTO item_aliases(id, item_id, alias, source, updated_at) VALUES (?, ?, ?, 'MANUAL', ?)",
                    (new_uuid(), item_id, al, now),
                )
            st.conn.execute(
                """INSERT INTO item_code_history(id, item_id, old_code, new_code, action, reason, operator_name, pc_id, changed_at)
                   VALUES (?, ?, NULL, ?, ?, ?, ?, ?, ?)""",
                (
                    new_uuid(),
                    item_id,
                    code,
                    "BRAND_OVERRIDE_CREATE" if body.brand_override else "CREATE",
                    body.override_reason if body.brand_override else "New official item created",
                    st.device_config["operator_name"],
                    st.device_config["origin_pc_id"],
                    now,
                ),
            )
            if body.brand_override or body.similarity_override:
                reason_joined = " | ".join(
                    p for p in [body.override_reason, body.similarity_override_reason] if p and p.strip()
                )
                st.conn.execute(
                    """INSERT INTO ai_decisions_log(
                        id, query_text, outcome, selected_item_id, assigned_part_no,
                        brand_override, similarity_override, override_reason, operator_name, origin_pc_id, created_at
                    ) VALUES (?, ?, 'NEW_PROPOSAL', ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        new_uuid(), body.name, item_id, code,
                        1 if body.brand_override else 0,
                        1 if body.similarity_override else 0,
                        reason_joined, st.device_config["operator_name"],
                        st.device_config["origin_pc_id"], now,
                    ),
                )
            if body.escalation_id:
                st.conn.execute(
                    "UPDATE escalation_queue SET status='RESOLVED', resolved_item_id=?, updated_at=? WHERE id=?",
                    (item_id, now, body.escalation_id),
                )
            upsert_item_fts(st.conn, item_id)
            tvec = st.embedder.embed_text(f"{std_name} {body.item_group_erp or ''}")
            upsert_text_vector(st.conn, item_id, tvec)
    except (InvalidJnpCodeError, SequenceExhaustedError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    row = st.conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
    return row_to_item_dict(st.conn, row)


@router.patch("/items/{item_id}")
def update_item(request: Request, item_id: str, body: ItemUpdateRequest):
    st = request.app.state.ctx
    row = st.conn.execute("SELECT * FROM items WHERE id=? AND deleted_at IS NULL", (item_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Item not found.")
    now = utc_now_iso()
    new_name = body.name.strip() if body.name is not None else row["name"]
    new_std = standardize_item_name(body.standardized_name) if body.standardized_name is not None else (
        standardize_item_name(new_name) if body.name is not None else row["standardized_name"]
    )
    new_norm = normalize_for_match(new_name)
    new_alt_uoms = json.dumps([u.upper().strip() for u in body.alt_uoms if u.strip()]) if body.alt_uoms is not None else row["alt_uoms_json"]
    new_attrs = json.dumps(body.attributes) if body.attributes is not None else row["attributes_json"]

    new_erp_id = body.erp_id.strip() if body.erp_id is not None and body.erp_id.strip() else row["erp_id"]
    if body.erp_id is not None and body.erp_id.strip() and body.erp_id.strip() != row["erp_id"]:
        dup_erp = st.conn.execute("SELECT id FROM items WHERE erp_id=? AND id!=?", (new_erp_id, item_id)).fetchone()
        if dup_erp:
            raise HTTPException(status_code=409, detail=f"ERP ID '{new_erp_id}' already belongs to another item.")
    next_sync_status = (
        row["erp_sync_status"]
        if row["erp_sync_status"] in ("PENDING_ADD", "PENDING_UPDATE")
        else ("PENDING_ADD" if not new_erp_id else "PENDING_UPDATE")
    )

    with write_tx(st.conn):
        st.conn.execute(
            """UPDATE items SET
                erp_id=?, name=?, standardized_name=?, normalized_name=?,
                short_name=?, oem_part_no=?, primary_uom=?, alt_uoms_json=?,
                hsn_code=?, item_group_erp=?, parent_group_erp=?, item_type_erp=?,
                tax_name=?, purchase_account=?, brand=?, attributes_json=?, ai_caption=?,
                record_status=?, needs_rename_note=0,
                needs_erp_export=1, erp_sync_status=?, curated_by_user=1,
                origin_pc_id=?, updated_at=?, sync_version=sync_version+1
               WHERE id=?""",
            (
                new_erp_id,
                new_name,
                new_std,
                new_norm,
                body.short_name if body.short_name is not None else row["short_name"],
                body.oem_part_no.upper().strip() if body.oem_part_no is not None else row["oem_part_no"],
                body.primary_uom.upper().strip() if body.primary_uom is not None else row["primary_uom"],
                new_alt_uoms,
                body.hsn_code if body.hsn_code is not None else row["hsn_code"],
                body.item_group_erp.strip() if body.item_group_erp is not None else row["item_group_erp"],
                body.parent_group_erp.strip() if body.parent_group_erp is not None else row["parent_group_erp"],
                body.item_type_erp.strip() if body.item_type_erp is not None else row["item_type_erp"],
                body.tax_name.strip() if body.tax_name is not None else row["tax_name"],
                body.purchase_account.strip() if body.purchase_account is not None else row["purchase_account"],
                body.brand.upper().strip() if body.brand is not None else row["brand"],
                new_attrs,
                body.ai_caption if body.ai_caption is not None else row["ai_caption"],
                body.record_status or row["record_status"],
                next_sync_status,
                st.device_config["origin_pc_id"],
                now,
                item_id,
            ),
        )
        if body.aliases is not None:
            st.conn.execute(
                "UPDATE item_aliases SET deleted_at=?, updated_at=? WHERE item_id=? AND deleted_at IS NULL",
                (now, now, item_id),
            )
            for al in sorted({a.strip().upper() for a in body.aliases if a.strip()}):
                st.conn.execute(
                    "INSERT INTO item_aliases(id, item_id, alias, source, updated_at) VALUES (?, ?, ?, 'MANUAL', ?)",
                    (new_uuid(), item_id, al, now),
                )
        upsert_item_fts(st.conn, item_id)
        tvec = st.embedder.embed_text(f"{new_std} {row['item_group_erp'] or ''}")
        upsert_text_vector(st.conn, item_id, tvec)

    updated = st.conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    return row_to_item_dict(st.conn, updated)


@router.post("/items/{item_id}/assign-code")
def assign_code(request: Request, item_id: str, body: AssignCodeRequest):
    st = request.app.state.ctx
    row = st.conn.execute("SELECT * FROM items WHERE id=? AND deleted_at IS NULL", (item_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Item not found.")
    if row["part_no_status"] in ("OFFICIAL_11", "OFFICIAL_EQ_12") and row["part_no"] and not body.allow_recode:
        raise HTTPException(status_code=409, detail=f"Item already has official code {row['part_no']}. Enable allow_recode to replace.")

    now = utc_now_iso()
    old_code = row["part_no"] or row["legacy_part_no"]
    legacy_to_keep = row["legacy_part_no"] or row["part_no"]
    is_eq12 = body.numbering_scheme == "EQ_12"

    try:
        with write_tx(st.conn):
            if is_eq12:
                code, mt, gr, tp, sp, rn = allocate_next_eq_code(
                    st.conn, body.group_code, body.eq_name_code or body.spec_code
                )
                new_status = "OFFICIAL_EQ_12"
                new_scheme = "EQ_12"
            else:
                code, mt, gr, tp, sp, rn = allocate_next_code(
                    st.conn, body.master_code, body.group_code, body.type_code, body.spec_code
                )
                _maybe_register_type_code(st.conn, mt, gr, tp, body.type_name, row["standardized_name"], now)
                new_status = "OFFICIAL_11"
                new_scheme = "GENERAL_11"
            st.conn.execute(
                """UPDATE items SET
                    part_no=?, conflict_code=NULL, legacy_part_no=?,
                    master_code=?, group_code=?, type_code=?, spec_code=?, run_no=?,
                    part_no_status=?, numbering_scheme=?, needs_erp_export=1, curated_by_user=1,
                    part_no_assigned_at=?, origin_pc_id=?, updated_at=?, sync_version=sync_version+1
                   WHERE id=?""",
                (code, legacy_to_keep, mt, gr, tp, sp, rn, new_status, new_scheme, now, st.device_config["origin_pc_id"], now, item_id),
            )
            st.conn.execute(
                """INSERT INTO item_code_history(id, item_id, old_code, new_code, action, reason, operator_name, pc_id, changed_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    new_uuid(),
                    item_id,
                    old_code,
                    code,
                    "RECODE" if old_code else "ASSIGN",
                    body.reason or ("Official 12-char EQ part code assigned" if is_eq12 else "Official 11-char code assigned"),
                    st.device_config["operator_name"],
                    st.device_config["origin_pc_id"],
                    now,
                ),
            )
            upsert_item_fts(st.conn, item_id)
    except (InvalidJnpCodeError, SequenceExhaustedError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    updated = st.conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    return row_to_item_dict(st.conn, updated)


@router.post("/items/{item_id}/fix-swap")
def fix_swap(request: Request, item_id: str):
    st = request.app.state.ctx
    row = st.conn.execute("SELECT * FROM items WHERE id=? AND deleted_at IS NULL", (item_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Item not found.")
    if not row["swapped_short_flag"]:
        raise HTTPException(status_code=400, detail="Item is not flagged as swapped.")

    old_short = row["short_name"] or ""
    old_part_raw = row["legacy_part_no"] or row["oem_part_no"] or ""
    status, off_part, leg_part, oem_part, _ = classify_raw_part_no(old_short, old_part_raw)
    now = utc_now_iso()
    mt = gr = tp = sp = rn = None
    scheme = "EQ_12" if status == "OFFICIAL_EQ_12" else "GENERAL_11"
    if off_part:
        parsed = parse_jnp_code(off_part)
        mt, gr, tp, sp, rn = (
            parsed.master_code,
            parsed.group_code,
            parsed.type_code,
            parsed.spec_code,
            parsed.run_no,
        )

    with write_tx(st.conn):
        st.conn.execute(
            """UPDATE items SET
                short_name=?, part_no=?, legacy_part_no=?, oem_part_no=?,
                master_code=?, group_code=?, type_code=?, spec_code=?, run_no=?,
                part_no_status=?, numbering_scheme=?, swapped_short_flag=0,
                needs_erp_export=1, curated_by_user=1,
                part_no_assigned_at=COALESCE(?, part_no_assigned_at),
                origin_pc_id=?, updated_at=?, sync_version=sync_version+1
               WHERE id=?""",
            (
                old_part_raw or None,
                off_part,
                leg_part,
                oem_part,
                mt, gr, tp, sp, rn,
                status,
                scheme,
                now if off_part else None,
                st.device_config["origin_pc_id"],
                now,
                item_id,
            ),
        )
        st.conn.execute(
            """INSERT INTO item_code_history(id, item_id, old_code, new_code, action, reason, operator_name, pc_id, changed_at)
               VALUES (?, ?, ?, ?, 'SWAP_FIX', 'Swapped Short Name <-> Item Part No.', ?, ?, ?)""",
            (
                new_uuid(), item_id, old_part_raw or None, off_part or leg_part,
                st.device_config["operator_name"], st.device_config["origin_pc_id"], now,
            ),
        )
        upsert_item_fts(st.conn, item_id)

    updated = st.conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    return row_to_item_dict(st.conn, updated)


@router.post("/items/merge")
def merge_items(request: Request, body: MergeItemsRequest):
    st = request.app.state.ctx
    if body.keep_id == body.drop_id:
        raise HTTPException(status_code=400, detail="Cannot merge an item with itself.")
    keep = st.conn.execute("SELECT * FROM items WHERE id=? AND deleted_at IS NULL", (body.keep_id,)).fetchone()
    drop = st.conn.execute("SELECT * FROM items WHERE id=? AND deleted_at IS NULL", (body.drop_id,)).fetchone()
    if not keep or not drop:
        raise HTTPException(status_code=404, detail="One or both items not found.")
    now = utc_now_iso()
    with write_tx(st.conn):
        # Repoint aliases & add dropped name as alias
        st.conn.execute(
            "UPDATE item_aliases SET item_id=?, updated_at=? WHERE item_id=? AND deleted_at IS NULL",
            (body.keep_id, now, body.drop_id),
        )
        st.conn.execute(
            "INSERT INTO item_aliases(id, item_id, alias, source, updated_at) VALUES (?, ?, ?, 'MERGE', ?)",
            (new_uuid(), body.keep_id, drop["standardized_name"], now),
        )
        # Repoint images (keep up to 5 active, rest soft-archived)
        st.conn.execute(
            "UPDATE item_images SET item_id=?, is_primary=0, updated_at=? WHERE item_id=? AND deleted_at IS NULL",
            (body.keep_id, now, body.drop_id),
        )
        st.conn.execute(
            "UPDATE vec_image_map SET item_id=? WHERE item_id=?",
            (body.keep_id, body.drop_id),
        )
        # Preserve legacy/oem identifiers if missing on keep
        st.conn.execute(
            """UPDATE items SET
                legacy_part_no=COALESCE(legacy_part_no, ?),
                oem_part_no=COALESCE(oem_part_no, ?),
                needs_erp_export=1, curated_by_user=1,
                origin_pc_id=?, updated_at=?, sync_version=sync_version+1
               WHERE id=?""",
            (drop["legacy_part_no"] or drop["part_no"], drop["oem_part_no"], st.device_config["origin_pc_id"], now, body.keep_id),
        )
        st.conn.execute(
            """UPDATE items SET
                record_status='MERGED', merged_into_id=?, dup_cluster_id=NULL,
                needs_erp_export=1, origin_pc_id=?, updated_at=?, sync_version=sync_version+1
               WHERE id=?""",
            (body.keep_id, st.device_config["origin_pc_id"], now, body.drop_id),
        )
        if drop["dup_cluster_id"]:
            rem = st.conn.execute(
                "SELECT COUNT(*) FROM items WHERE dup_cluster_id=? AND record_status='ACTIVE'",
                (drop["dup_cluster_id"],),
            ).fetchone()[0]
            if rem < 2:
                st.conn.execute(
                    "UPDATE duplicate_clusters SET status='RESOLVED', updated_at=? WHERE id=?",
                    (now, drop["dup_cluster_id"]),
                )
                st.conn.execute("UPDATE items SET dup_cluster_id=NULL WHERE dup_cluster_id=?", (drop["dup_cluster_id"],))
        st.conn.execute(
            """INSERT INTO item_code_history(id, item_id, old_code, new_code, action, reason, operator_name, pc_id, changed_at)
               VALUES (?, ?, ?, ?, 'MERGE_IN', ?, ?, ?, ?)""",
            (
                new_uuid(), body.keep_id, drop["part_no"] or drop["legacy_part_no"], keep["part_no"],
                f"Merged ERP #{drop['erp_id'] or drop['id']} ({drop['name']})",
                st.device_config["operator_name"], st.device_config["origin_pc_id"], now,
            ),
        )
        upsert_item_fts(st.conn, body.keep_id)
        upsert_item_fts(st.conn, body.drop_id)

    return row_to_item_dict(st.conn, st.conn.execute("SELECT * FROM items WHERE id=?", (body.keep_id,)).fetchone())


@router.patch("/items/{item_id}/erp-checklist")
def update_erp_checklist(request: Request, item_id: str, body: ErpChecklistUpdateRequest):
    st = request.app.state.ctx
    row = st.conn.execute("SELECT * FROM items WHERE id=? AND deleted_at IS NULL", (item_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Item not found.")
    try:
        cur_cl = json.loads(row["erp_checklist_json"] or "{}")
    except Exception:
        cur_cl = {}
    for k, v in body.checklist.items():
        cur_cl[str(k)[:40]] = bool(v)

    new_erp_id = row["erp_id"]
    if body.erp_id is not None:
        cleaned = body.erp_id.strip()
        if cleaned:
            dup = st.conn.execute("SELECT id FROM items WHERE erp_id=? AND id!=?", (cleaned, item_id)).fetchone()
            if dup:
                raise HTTPException(status_code=409, detail=f"ERP ID '{cleaned}' already belongs to another item.")
            new_erp_id = cleaned

    remind_val = body.remind_after if body.remind_after is not None else row["erp_remind_after"]
    with write_tx(st.conn):
        st.conn.execute(
            "UPDATE items SET erp_checklist_json=?, erp_id=?, erp_remind_after=?, updated_at=? WHERE id=?",
            (json.dumps(cur_cl), new_erp_id, remind_val or None, utc_now_iso(), item_id),
        )
        upsert_item_fts(st.conn, item_id)
    updated = st.conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    return row_to_item_dict(st.conn, updated)


@router.post("/items/{item_id}/mark-erp-added")
def mark_erp_added(request: Request, item_id: str, body: MarkErpAddedRequest):
    st = request.app.state.ctx
    row = st.conn.execute("SELECT * FROM items WHERE id=? AND deleted_at IS NULL", (item_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Item not found.")
    final_erp_id = (body.erp_id or "").strip() or (row["erp_id"] or "").strip()
    # Locked /grill-me decision: Nway ERP ID is REQUIRED for single new (PENDING_ADD) items!
    if row["erp_sync_status"] == "PENDING_ADD" and not final_erp_id:
        raise HTTPException(
            status_code=400,
            detail="Enter the newly assigned Nway ERP ID before marking this new item as Added to Nway ERP.",
        )
    if final_erp_id and final_erp_id != row["erp_id"]:
        dup = st.conn.execute("SELECT id FROM items WHERE erp_id=? AND id!=?", (final_erp_id, item_id)).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail=f"ERP ID '{final_erp_id}' already belongs to another item.")

    try:
        cur_cl = json.loads(row["erp_checklist_json"] or "{}")
    except Exception:
        cur_cl = {}
    cur_cl["entered_in_nway"] = True
    now = utc_now_iso()
    with write_tx(st.conn):
        st.conn.execute(
            """UPDATE items SET
                erp_id=?, needs_erp_export=0, erp_sync_status='ADDED_TO_ERP',
                erp_checklist_json=?, erp_added_at=?, erp_remind_after=NULL,
                updated_at=?, sync_version=sync_version+1
               WHERE id=?""",
            (final_erp_id or None, json.dumps(cur_cl), now, now, item_id),
        )
        st.conn.execute(
            """INSERT INTO item_code_history(id, item_id, old_code, new_code, action, reason, operator_name, pc_id, changed_at)
               VALUES (?, ?, ?, ?, 'ERP_ADDED', ?, ?, ?, ?)""",
            (
                new_uuid(),
                item_id,
                row["part_no"],
                final_erp_id or row["part_no"],
                (body.note or f"Confirmed entered into Nway ERP (ID: {final_erp_id or 'existing'})").strip()[:200],
                st.device_config["operator_name"],
                st.device_config["origin_pc_id"],
                now,
            ),
        )
        upsert_item_fts(st.conn, item_id)
    updated = st.conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    return row_to_item_dict(st.conn, updated)


@router.patch("/duplicates/{cluster_id}")
def dismiss_cluster(request: Request, cluster_id: str):
    conn = request.app.state.ctx.conn
    now = utc_now_iso()
    with write_tx(conn):
        conn.execute("UPDATE duplicate_clusters SET status='DISMISSED', updated_at=? WHERE id=?", (now, cluster_id))
        conn.execute("UPDATE items SET dup_cluster_id=NULL WHERE dup_cluster_id=?", (cluster_id,))
    return {"id": cluster_id, "status": "DISMISSED"}


@router.post("/items/check-similarity")
def check_similarity(request: Request, body: SimilarityCheckRequest):
    st = request.app.state.ctx
    return find_similar_items(
        st.conn,
        st.embedder,
        query_text=body.query_text,
        item_group_erp=body.item_group_erp,
        master_code=body.master_code,
        exclude_id=body.exclude_id,
        limit=body.limit,
    )


@router.post("/items/{item_id}/add-alias")
def add_item_alias(request: Request, item_id: str, body: AddAliasRequest):
    st = request.app.state.ctx
    row = st.conn.execute("SELECT id, standardized_name FROM items WHERE id=? AND deleted_at IS NULL", (item_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Item not found.")
    alias_clean = body.alias.strip().upper()
    if not alias_clean:
        raise HTTPException(status_code=400, detail="Alias cannot be empty.")
    now = utc_now_iso()
    exists = st.conn.execute(
        "SELECT id FROM item_aliases WHERE item_id=? AND upper(alias)=? AND deleted_at IS NULL",
        (item_id, alias_clean),
    ).fetchone()
    with write_tx(st.conn):
        if not exists:
            st.conn.execute(
                "INSERT INTO item_aliases(id, item_id, alias, source, updated_at) VALUES (?, ?, ?, ?, ?)",
                (new_uuid(), item_id, alias_clean, body.source[:24] or "LEARNED", now),
            )
            st.conn.execute(
                "UPDATE items SET needs_erp_export=1, curated_by_user=1, updated_at=?, sync_version=sync_version+1 WHERE id=?",
                (now, item_id),
            )
        upsert_item_fts(st.conn, item_id)
    updated = st.conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
    return {"item": row_to_item_dict(st.conn, updated), "added_alias": alias_clean, "already_existed": bool(exists)}


@router.post("/duplicates/scan-similar")
def run_similarity_scan(request: Request):
    st = request.app.state.ctx
    res = scan_similar_clusters(st.conn, st.embedder)
    return res


@router.post("/duplicates/dismiss-pair")
def dismiss_pair(request: Request, body: DismissPairRequest):
    st = request.app.state.ctx
    pk = dismiss_similarity_pair(
        st.conn,
        body.item_id_a,
        body.item_id_b,
        reason=body.reason,
        operator_name=st.device_config["operator_name"],
    )
    return {"pair_key": pk, "status": "DISMISSED"}


@router.post("/items/{item_id}/images")
async def upload_item_image(request: Request, item_id: str, file: UploadFile = File(...)):
    st = request.app.state.ctx
    row = st.conn.execute("SELECT id FROM items WHERE id=? AND deleted_at IS NULL", (item_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Item not found.")
    active_cnt = int(
        st.conn.execute("SELECT COUNT(*) FROM item_images WHERE item_id=? AND deleted_at IS NULL", (item_id,)).fetchone()[0]
    )
    if active_cnt >= st.settings.max_images_per_item:
        raise HTTPException(status_code=400, detail=f"Max {st.settings.max_images_per_item} photos allowed per item.")
    raw = await file.read()
    try:
        stored = save_item_image(
            raw,
            st.settings.data_dir,
            st.settings.images_orig_dir,
            st.settings.images_thumbs_dir,
            max_bytes=st.settings.max_upload_bytes,
        )
    except InvalidUploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    img_id = new_uuid()
    now = utc_now_iso()
    ivec = st.embedder.embed_image_bytes(stored.thumb_bytes)
    vec_b64 = pack_vec_b64_f16(ivec) if ivec is not None else None
    is_primary = 1 if active_cnt == 0 else 0

    with write_tx(st.conn):
        st.conn.execute(
            """INSERT INTO item_images(
                id, item_id, file_path, thumb_path, sha256, is_primary,
                width, height, vec_b64_f16, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (img_id, item_id, stored.orig_rel_path, stored.thumb_rel_path, stored.sha256, is_primary, stored.width, stored.height, vec_b64, now),
        )
        upsert_image_vector(st.conn, img_id, item_id, ivec)
        st.conn.execute("UPDATE items SET updated_at=?, sync_version=sync_version+1 WHERE id=?", (now, item_id))

    return {
        "id": img_id,
        "item_id": item_id,
        "thumb_url": f"/api/files/{stored.thumb_rel_path}",
        "orig_url": f"/api/files/{stored.orig_rel_path}",
        "sha256": stored.sha256,
        "is_primary": bool(is_primary),
        "width": stored.width,
        "height": stored.height,
        "has_visual_vector": ivec is not None,
    }


@router.patch("/items/{item_id}/images/{image_id}/primary")
def set_primary_image(request: Request, item_id: str, image_id: str):
    conn = request.app.state.ctx.conn
    now = utc_now_iso()
    with write_tx(conn):
        conn.execute("UPDATE item_images SET is_primary=0, updated_at=? WHERE item_id=? AND deleted_at IS NULL", (now, item_id))
        cur = conn.execute("UPDATE item_images SET is_primary=1, updated_at=? WHERE id=? AND item_id=? AND deleted_at IS NULL", (now, image_id, item_id))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Image not found.")
    return {"item_id": item_id, "primary_image_id": image_id}


@router.delete("/items/{item_id}/images/{image_id}")
def delete_item_image(request: Request, item_id: str, image_id: str):
    conn = request.app.state.ctx.conn
    now = utc_now_iso()
    with write_tx(conn):
        cur = conn.execute(
            "UPDATE item_images SET deleted_at=?, is_primary=0, updated_at=? WHERE id=? AND item_id=? AND deleted_at IS NULL",
            (now, now, image_id, item_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Image not found.")
        delete_image_vector(conn, image_id)
        # Promote another active image if any
        nxt = conn.execute(
            "SELECT id FROM item_images WHERE item_id=? AND deleted_at IS NULL ORDER BY updated_at DESC LIMIT 1",
            (item_id,),
        ).fetchone()
        if nxt:
            conn.execute("UPDATE item_images SET is_primary=1 WHERE id=?", (nxt["id"],))
    return {"deleted": True, "image_id": image_id}


@router.get("/files/{rel_path:path}")
def serve_data_file(request: Request, rel_path: str):
    """Serve ONLY validated image files under data/images/{orig,thumbs}/ (never DB/config/logs)."""
    st = request.app.state.ctx
    clean_rel = rel_path.replace("\\", "/").lstrip("/")
    if not (clean_rel.startswith("images/orig/") or clean_rel.startswith("images/thumbs/")):
        raise HTTPException(status_code=403, detail="Access restricted to item images.")
    if Path(clean_rel).suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
        raise HTTPException(status_code=403, detail="Unsupported file type.")
    try:
        target: Path = safe_resolve_under(st.settings.data_dir, clean_rel)
    except InvalidUploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found.")
    return FileResponse(str(target))


@router.post("/backfill/suggest-rules")
def backfill_suggest_rules(
    request: Request,
    queue: str = "unassigned",
    limit: int = 100,
    offset: int = 0,
    item_ids: list[str] | None = Body(default=None),
):
    conn = request.app.state.ctx.conn
    if item_ids:
        clean_ids = [i for i in item_ids[:200] if i]
        placeholders = ",".join("?" for _ in clean_ids)
        rows = conn.execute(
            f"SELECT * FROM items WHERE id IN ({placeholders}) AND deleted_at IS NULL",
            clean_ids,
        ).fetchall()
    else:
        if queue == "nonmanual":
            where = "record_status='ACTIVE' AND part_no_status='NONMANUAL_11' AND deleted_at IS NULL"
        elif queue == "legacy":
            where = "record_status='ACTIVE' AND part_no_status IN ('LEGACY_NONSTD', 'OEM_ONLY') AND deleted_at IS NULL"
        else:
            where = "record_status='ACTIVE' AND part_no_status='UNASSIGNED' AND deleted_at IS NULL"
        rows = conn.execute(
            f"SELECT * FROM items WHERE {where} ORDER BY COALESCE(dup_cluster_id, ''), name LIMIT ? OFFSET ?",
            (limit, offset),
        ).fetchall()
    suggestions = []
    for r in rows:
        s = rule_suggest_for_item(conn, r)
        try:
            prev = preview_next_code(conn, s["master_code"], s["group_code"], s["type_code"], s["spec_code"])
            s["preview_code"] = prev["code"]
            s["valid"] = True
        except (InvalidJnpCodeError, SequenceExhaustedError) as exc:
            s["preview_code"] = None
            s["valid"] = False
            s["note"] = str(exc)
        suggestions.append(s)
    return {"queue": queue, "count": len(suggestions), "suggestions": suggestions}


@router.post("/backfill/commit")
def backfill_commit(request: Request, body: BackfillCommitRequest):
    st = request.app.state.ctx
    now = utc_now_iso()
    committed: list[dict] = []
    errors: list[dict] = []

    for entry in body.items:
        row = st.conn.execute("SELECT * FROM items WHERE id=? AND deleted_at IS NULL", (entry.item_id,)).fetchone()
        if not row:
            errors.append({"item_id": entry.item_id, "error": "Item not found"})
            continue
        try:
            with write_tx(st.conn):
                code, mt, gr, tp, sp, rn = allocate_next_code(
                    st.conn, entry.master_code, entry.group_code, entry.type_code, entry.spec_code
                )
                _maybe_register_type_code(st.conn, mt, gr, tp, entry.type_name, row["standardized_name"], now)
                old_code = row["part_no"] or row["legacy_part_no"]
                legacy_keep = row["legacy_part_no"] or row["part_no"]
                st.conn.execute(
                    """UPDATE items SET
                        part_no=?, legacy_part_no=?, master_code=?, group_code=?, type_code=?, spec_code=?, run_no=?,
                        part_no_status='OFFICIAL_11', needs_erp_export=1, curated_by_user=1,
                        part_no_assigned_at=?, origin_pc_id=?, updated_at=?, sync_version=sync_version+1
                       WHERE id=?""",
                    (code, legacy_keep, mt, gr, tp, sp, rn, now, st.device_config["origin_pc_id"], now, entry.item_id),
                )
                st.conn.execute(
                    """INSERT INTO item_code_history(id, item_id, old_code, new_code, action, reason, operator_name, pc_id, changed_at)
                       VALUES (?, ?, ?, ?, 'BACKFILL', 'Batch backfill assignment', ?, ?, ?)""",
                    (new_uuid(), entry.item_id, old_code, code, st.device_config["operator_name"], st.device_config["origin_pc_id"], now),
                )
                upsert_item_fts(st.conn, entry.item_id)
                committed.append({"item_id": entry.item_id, "part_no": code})
        except (InvalidJnpCodeError, SequenceExhaustedError) as exc:
            errors.append({"item_id": entry.item_id, "error": str(exc)})

    return {"committed": committed, "errors": errors}
