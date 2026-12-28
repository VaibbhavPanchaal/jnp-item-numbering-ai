from __future__ import annotations

import shutil
import sqlite3
import threading
import time
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.config import save_device_config
from app.db import backup_database, connect_db, init_db, list_backups, verify_sqlite_integrity
from app.schemas import DeviceSettingsRequest
from app.services.storage import InvalidUploadError, safe_resolve_under

router = APIRouter(prefix="/api", tags=["system"])


class RestoreBackupRequest(BaseModel):
    filename: str


@router.get("/settings")
def get_settings(request: Request):
    st = request.app.state.ctx
    return {
        "device": st.device_config,
        "backups": list_backups(st.settings.backups_dir),
    }


@router.put("/settings")
def update_settings(request: Request, body: DeviceSettingsRequest):
    st = request.app.state.ctx
    cfg = dict(st.device_config)
    if body.operator_name is not None:
        cfg["operator_name"] = body.operator_name.strip()
    if body.nas_sync_path is not None:
        cfg["nas_sync_path"] = body.nas_sync_path.strip()
    if body.theme is not None:
        cfg["theme"] = body.theme
    st.device_config = save_device_config(st.settings, cfg)
    return {"device": st.device_config}


@router.post("/system/backup")
def create_backup(request: Request):
    st = request.app.state.ctx
    dest = backup_database(
        st.conn,
        st.settings.backups_dir,
        reason="manual",
        keep=st.settings.max_backups_kept,
    )
    return {"created": dest.name, "backups": list_backups(st.settings.backups_dir)}


@router.get("/system/backups")
def get_backups(request: Request):
    st = request.app.state.ctx
    return {"backups": list_backups(st.settings.backups_dir)}


@router.post("/system/restore")
def restore_backup(request: Request, body: RestoreBackupRequest):
    st = request.app.state.ctx
    try:
        src: Path = safe_resolve_under(st.settings.backups_dir, body.filename)
    except InvalidUploadError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not src.exists() or not src.name.endswith(".db"):
        raise HTTPException(status_code=404, detail="Backup snapshot not found.")
    if not verify_sqlite_integrity(src):
        raise HTTPException(status_code=400, detail="Backup snapshot failed SQLite integrity check.")

    # Save current DB before restoring
    safety = backup_database(st.conn, st.settings.backups_dir, reason="pre-restore", keep=st.settings.max_backups_kept)
    db_path = st.settings.db_path
    try:
        st.conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
    except Exception:
        pass
    st.conn.close()
    for suffix in ("-wal", "-shm"):
        sidecar = Path(str(db_path) + suffix)
        sidecar.unlink(missing_ok=True)
    shutil.copy2(src, db_path)
    st.conn = connect_db(db_path)
    init_db(st.conn)
    return {
        "restored_from": src.name,
        "safety_backup": safety.name,
        "backups": list_backups(st.settings.backups_dir),
    }


@router.post("/heartbeat")
def heartbeat(request: Request):
    request.app.state.ctx.last_heartbeat = time.monotonic()
    return {"ok": True}


@router.post("/system/shutdown")
def shutdown(request: Request):
    st = request.app.state.ctx
    try:
        st.conn.execute("PRAGMA optimize;")
        st.conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
    except sqlite3.Error:
        pass
    if st.shutdown_hook:
        threading.Timer(0.3, st.shutdown_hook).start()
    return {"status": "shutting_down"}
