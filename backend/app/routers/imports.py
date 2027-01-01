from __future__ import annotations

import threading

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response

from app.db import set_meta, utc_now_iso, write_tx
from app.schemas import MarkUploadedRequest
from app.services.erp_import_service import (
    analyze_erp_records,
    commit_erp_import,
    export_audit_csv_bytes,
    export_nway_xlsx_bytes,
    parse_erp_bytes,
)
from app.services.onnx_embedder import rebuild_vectors
from app.services.search_service import rows_to_item_dicts

router = APIRouter(prefix="/api", tags=["imports"])


@router.post("/import/preview")
async def preview_import(request: Request, file: UploadFile = File(...)):
    conn = request.app.state.ctx.conn
    raw = await file.read()
    try:
        records = parse_erp_bytes(file.filename or "upload.xls", raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return analyze_erp_records(records, conn=conn)


@router.post("/import/commit")
async def commit_import(
    request: Request,
    file: UploadFile = File(...),
    overwrite_curated: bool = Form(False),
):
    st = request.app.state.ctx
    raw = await file.read()
    try:
        records = parse_erp_bytes(file.filename or "upload.xls", raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not records:
        raise HTTPException(status_code=400, detail="No valid item rows found in file.")
    res = commit_erp_import(
        st.conn,
        records,
        origin_pc_id=st.device_config["origin_pc_id"],
        backups_dir=st.settings.backups_dir,
        overwrite_curated=overwrite_curated,
        create_backup=True,
    )
    # Auto-build AI text/image vectors in background right after ERP import (non-blocking)
    if not st.index_job.get("running"):
        def _bg_index() -> None:
            st.index_job["running"] = True
            try:
                vec_stats = rebuild_vectors(st.conn, st.embedder, data_dir=st.settings.data_dir, only_missing=True)
                st.index_job["last_result"] = vec_stats
            except Exception:
                pass
            finally:
                st.index_job["running"] = False

        threading.Thread(target=_bg_index, daemon=True).start()
        res["vector_index_started"] = True
    return res


@router.get("/export/nway-xlsx")
def export_nway_xlsx(request: Request, changed_only: bool = Query(True)):
    conn = request.app.state.ctx.conn
    data, exported_ids = export_nway_xlsx_bytes(conn, changed_only=changed_only)
    fname = "JNP_Nway_Update_Delta.xlsx" if changed_only else "JNP_Nway_Full_Catalog.xlsx"
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{fname}"',
            "X-Exported-Count": str(len(exported_ids)),
        },
    )


@router.get("/export/pending-ids")
def pending_export_ids(request: Request):
    conn = request.app.state.ctx.conn
    rows = conn.execute(
        "SELECT * FROM items WHERE needs_erp_export=1 AND deleted_at IS NULL ORDER BY updated_at DESC"
    ).fetchall()
    now_dt = datetime.now(timezone.utc)
    cutoff_iso = (now_dt - timedelta(hours=24)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    now_iso = now_dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    items = rows_to_item_dicts(conn, rows, include_images=True)
    new_cnt = 0
    upd_cnt = 0
    overdue_cnt = 0
    for it in items:
        is_new = it.get("erp_sync_status") == "PENDING_ADD" or not (it.get("erp_id") or "").strip()
        if is_new:
            new_cnt += 1
        else:
            upd_cnt += 1
        remind_after = it.get("erp_remind_after") or ""
        snoozed = bool(remind_after and remind_after > now_iso)
        is_overdue = (not snoozed) and (it.get("updated_at") or "") < cutoff_iso
        it["is_overdue"] = is_overdue
        it["is_snoozed"] = snoozed
        if is_overdue:
            overdue_cnt += 1
    return {
        "count": len(items),
        "new_count": new_cnt,
        "update_count": upd_cnt,
        "overdue_count": overdue_cnt,
        "items": items,
    }


@router.post("/export/mark-uploaded")
def mark_uploaded(request: Request, body: MarkUploadedRequest):
    conn = request.app.state.ctx.conn
    now = utc_now_iso()
    with write_tx(conn):
        if body.item_ids:
            placeholders = ",".join("?" for _ in body.item_ids)
            conn.execute(
                f"UPDATE items SET needs_erp_export = 0, erp_sync_status = 'ADDED_TO_ERP', erp_added_at = ?, erp_remind_after = NULL WHERE id IN ({placeholders})",
                [now, *body.item_ids],
            )
        else:
            conn.execute(
                "UPDATE items SET needs_erp_export = 0, erp_sync_status = 'ADDED_TO_ERP', erp_added_at = ?, erp_remind_after = NULL WHERE needs_erp_export = 1",
                (now,),
            )
        set_meta(conn, "last_erp_export_at", now)
    return {"marked_at": now, "remaining": int(conn.execute("SELECT COUNT(*) FROM items WHERE needs_erp_export=1").fetchone()[0])}


@router.get("/export/audit-csv")
def export_audit_csv(request: Request):
    conn = request.app.state.ctx.conn
    data = export_audit_csv_bytes(conn)
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="JNP_Item_Audit_Full.csv"'},
    )
