from __future__ import annotations

import threading

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.config import save_device_config

router = APIRouter(prefix="/api/updates", tags=["updates"])


class SkipUpdateRequest(BaseModel):
    version: str


@router.get("/status")
def get_update_status(request: Request):
    st = request.app.state.ctx
    return st.updater.snapshot(
        auto_check_enabled=bool(st.device_config.get("auto_check_updates", True)),
        skipped_version=str(st.device_config.get("skipped_update_version") or ""),
    )


@router.post("/check")
def check_update_now(request: Request):
    st = request.app.state.ctx
    auto_dl = bool(st.device_config.get("auto_check_updates", True))
    st.updater.check(auto_download=auto_dl)
    return st.updater.snapshot(
        auto_check_enabled=auto_dl,
        skipped_version=str(st.device_config.get("skipped_update_version") or ""),
    )


@router.post("/download")
def download_update(request: Request):
    st = request.app.state.ctx
    started = st.updater.start_download_async()
    if not started and st.updater.download_state not in ("downloading", "verifying", "staged"):
        raise HTTPException(status_code=400, detail="No app patch update is available to download.")
    return st.updater.snapshot(
        auto_check_enabled=bool(st.device_config.get("auto_check_updates", True)),
        skipped_version=str(st.device_config.get("skipped_update_version") or ""),
    )


@router.post("/apply")
def apply_update(request: Request):
    st = request.app.state.ctx
    try:
        return st.updater.apply_staged(st.conn, st.shutdown_hook)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/skip")
def skip_update(request: Request, body: SkipUpdateRequest):
    st = request.app.state.ctx
    cfg = dict(st.device_config)
    cfg["skipped_update_version"] = body.version.strip()
    st.device_config = save_device_config(st.settings, cfg)
    return st.updater.snapshot(
        auto_check_enabled=bool(st.device_config.get("auto_check_updates", True)),
        skipped_version=str(st.device_config.get("skipped_update_version") or ""),
    )


def start_background_update_check(state) -> None:
    """Silent non-blocking check + background patch download on launch."""
    if not state.device_config.get("auto_check_updates", True):
        return

    def _run() -> None:
        state.updater.check(auto_download=True)

    threading.Thread(target=_run, daemon=True).start()
