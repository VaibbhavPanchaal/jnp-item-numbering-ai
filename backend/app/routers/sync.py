from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import Response

from app.config import save_device_config
from app.db import get_meta, utc_now_iso, write_tx
from app.models.jnp_code import allocate_next_code, InvalidJnpCodeError, SequenceExhaustedError
from app.schemas import AssignCodeRequest, DeviceSettingsRequest
from app.services.nas_sync_service import (
    export_sync_zip_bytes,
    import_sync_zip_bytes,
    run_nas_sync,
)

router = APIRouter(prefix="/api/sync", tags=["sync"])


@router.get("/status")
def sync_status(request: Request):
    st = request.app.state.ctx
    nas_str = str(st.device_config.get("nas_sync_path") or "").strip()
    reachable = False
    if nas_str:
        try:
            p = Path(nas_str)
            reachable = p.exists() and p.is_dir()
        except Exception:
            reachable = False
    history = [
        dict(r) for r in st.conn.execute("SELECT * FROM sync_history ORDER BY applied_at DESC LIMIT 30").fetchall()
    ]
    conflicts = int(
        st.conn.execute(
            "SELECT COUNT(*) FROM items WHERE part_no_status='SYNC_CONFLICT' AND deleted_at IS NULL"
        ).fetchone()[0]
    )
    return {
        "origin_pc_id": st.device_config["origin_pc_id"],
        "operator_name": st.device_config["operator_name"],
        "nas_sync_path": nas_str,
        "nas_reachable": reachable,
        "last_pushed_at": get_meta(st.conn, "last_pushed_at", ""),
        "last_nas_sync_at": get_meta(st.conn, "last_nas_sync_at", ""),
        "conflicts_count": conflicts,
        "history": history,
    }


@router.put("/config")
def update_sync_config(request: Request, body: DeviceSettingsRequest):
    st = request.app.state.ctx
    cfg = dict(st.device_config)
    if body.nas_sync_path is not None:
        cfg["nas_sync_path"] = body.nas_sync_path.strip()
    if body.operator_name is not None:
        cfg["operator_name"] = body.operator_name.strip()
    if body.theme is not None:
        cfg["theme"] = body.theme
    st.device_config = save_device_config(st.settings, cfg)
    return sync_status(request)


@router.post("/run-nas")
def run_nas(request: Request):
    st = request.app.state.ctx
    nas_str = str(st.device_config.get("nas_sync_path") or "").strip()
    if not nas_str:
        raise HTTPException(status_code=400, detail="Configure the QNAP NAS folder path first.")
    try:
        return run_nas_sync(
            st.conn,
            nas_path=Path(nas_str),
            origin_pc_id=st.device_config["origin_pc_id"],
            local_data_dir=st.settings.data_dir,
            local_thumbs_dir=st.settings.images_thumbs_dir,
            backups_dir=st.settings.backups_dir,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"NAS sync failed: {exc}") from exc


@router.get("/export-zip")
def export_zip(request: Request, full: bool = False):
    st = request.app.state.ctx
    since = "" if full else get_meta(st.conn, "last_pushed_at", "")
    data, fname, count = export_sync_zip_bytes(
        st.conn,
        origin_pc_id=st.device_config["origin_pc_id"],
        local_thumbs_dir=st.settings.images_thumbs_dir,
        since_ts=since,
    )
    return Response(
        content=data,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{fname}"',
            "X-Delta-Count": str(count),
        },
    )


@router.post("/import-zip")
async def import_zip(request: Request, file: UploadFile = File(...)):
    st = request.app.state.ctx
    raw = await file.read()
    try:
        return import_sync_zip_bytes(
            st.conn,
            raw,
            origin_pc_id=st.device_config["origin_pc_id"],
            local_data_dir=st.settings.data_dir,
            local_thumbs_dir=st.settings.images_thumbs_dir,
            backups_dir=st.settings.backups_dir,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid sync zip: {exc}") from exc


@router.post("/conflicts/{item_id}/resolve")
def resolve_conflict(request: Request, item_id: str, body: AssignCodeRequest):
    from app.db import new_uuid, upsert_item_fts

    st = request.app.state.ctx
    row = st.conn.execute("SELECT * FROM items WHERE id=? AND part_no_status='SYNC_CONFLICT'", (item_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Conflict item not found.")
    now = utc_now_iso()
    try:
        with write_tx(st.conn):
            code, mt, gr, tp, sp, rn = allocate_next_code(
                st.conn, body.master_code, body.group_code, body.type_code, body.spec_code
            )
            st.conn.execute(
                """UPDATE items SET part_no=?, conflict_code=NULL, master_code=?, group_code=?,
                   type_code=?, spec_code=?, run_no=?, part_no_status='OFFICIAL_11',
                   needs_erp_export=1, curated_by_user=1, part_no_assigned_at=?,
                   origin_pc_id=?, updated_at=?, sync_version=sync_version+1
                   WHERE id=?""",
                (code, mt, gr, tp, sp, rn, now, st.device_config["origin_pc_id"], now, item_id),
            )
            st.conn.execute(
                """INSERT INTO item_code_history(id, item_id, old_code, new_code, action, reason, operator_name, pc_id, changed_at)
                   VALUES (?, ?, ?, ?, 'RESOLVE_CONFLICT', ?, ?, ?, ?)""",
                (
                    new_uuid(), item_id, row["conflict_code"], code,
                    body.reason or "Offline NAS sync collision resolved",
                    st.device_config["operator_name"], st.device_config["origin_pc_id"], now,
                ),
            )
            upsert_item_fts(st.conn, item_id)
    except (InvalidJnpCodeError, SequenceExhaustedError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"id": item_id, "part_no": code, "part_no_status": "OFFICIAL_11"}
