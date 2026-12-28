from __future__ import annotations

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
    return commit_erp_import(
        st.conn,
        records,
        origin_pc_id=st.device_config["origin_pc_id"],
        backups_dir=st.settings.backups_dir,
        overwrite_curated=overwrite_curated,
        create_backup=True,
    )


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
    rows = conn.execute("SELECT id, erp_id, part_no, standardized_name, updated_at FROM items WHERE needs_erp_export=1 AND deleted_at IS NULL ORDER BY updated_at DESC").fetchall()
    return {"count": len(rows), "items": [dict(r) for r in rows]}


@router.post("/export/mark-uploaded")
def mark_uploaded(request: Request, body: MarkUploadedRequest):
    conn = request.app.state.ctx.conn
    now = utc_now_iso()
    with write_tx(conn):
        if body.item_ids:
            placeholders = ",".join("?" for _ in body.item_ids)
            conn.execute(f"UPDATE items SET needs_erp_export = 0 WHERE id IN ({placeholders})", body.item_ids)
        else:
            conn.execute("UPDATE items SET needs_erp_export = 0 WHERE needs_erp_export = 1")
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
