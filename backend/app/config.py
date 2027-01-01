from __future__ import annotations

import json
import os
import sys
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def get_app_root() -> Path:
    """Return the root folder holding models/, runtime/, ui/, data/."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    # Dev layout: item-numbering-app/backend/app/config.py -> item-numbering-app/
    return Path(__file__).resolve().parents[2]


@dataclass
class Settings:
    app_root: Path = field(default_factory=get_app_root)
    data_dir: Path = field(init=False)
    db_path: Path = field(init=False)
    images_orig_dir: Path = field(init=False)
    images_thumbs_dir: Path = field(init=False)
    backups_dir: Path = field(init=False)
    logs_dir: Path = field(init=False)
    updates_dir: Path = field(init=False)
    models_dir: Path = field(init=False)
    runtime_dir: Path = field(init=False)
    ui_dist_dir: Path = field(init=False)
    device_config_path: Path = field(init=False)

    llama_server_url: str = ""
    vlm_model_name: str = "Qwen3-VL-4B-Instruct"
    vlm_timeout_sec: float = 120.0
    disable_onnx: bool = False
    disable_vlm: bool = False
    max_upload_bytes: int = 10 * 1024 * 1024  # 10 MB
    max_images_per_item: int = 5
    max_backups_kept: int = 10
    heartbeat_timeout_sec: float = 30.0
    match_found_threshold: float = 0.85
    match_possible_threshold: float = 0.55

    def __post_init__(self) -> None:
        env_data = os.getenv("JNP_APP_DATA_DIR", "").strip()
        self.data_dir = Path(env_data).resolve() if env_data else self.app_root / "data"
        self.db_path = self.data_dir / "items.db"
        self.images_orig_dir = self.data_dir / "images" / "orig"
        self.images_thumbs_dir = self.data_dir / "images" / "thumbs"
        self.backups_dir = self.data_dir / "backups"
        self.logs_dir = self.data_dir / "logs"
        self.updates_dir = self.data_dir / "updates"
        self.device_config_path = self.data_dir / "device.json"

        env_models = os.getenv("JNP_MODELS_DIR", "").strip()
        self.models_dir = Path(env_models).resolve() if env_models else self.app_root / "models"

        env_runtime = os.getenv("JNP_RUNTIME_DIR", "").strip()
        self.runtime_dir = Path(env_runtime).resolve() if env_runtime else self.app_root / "runtime"

        env_ui = os.getenv("JNP_UI_DIST_DIR", "").strip()
        if env_ui:
            self.ui_dist_dir = Path(env_ui).resolve()
        elif (self.app_root / "ui" / "index.html").exists():
            self.ui_dist_dir = self.app_root / "ui"
        else:
            self.ui_dist_dir = self.app_root / "frontend" / "dist"

        self.llama_server_url = os.getenv("JNP_LLAMA_SERVER_URL", "").strip().rstrip("/")
        self.vlm_model_name = os.getenv("JNP_VLM_MODEL_NAME", self.vlm_model_name).strip()
        self.disable_onnx = os.getenv("JNP_DISABLE_ONNX", "0").strip() == "1"
        self.disable_vlm = os.getenv("JNP_DISABLE_VLM", "0").strip() == "1"

        self.ensure_dirs()

    def ensure_dirs(self) -> None:
        for p in (
            self.data_dir,
            self.images_orig_dir,
            self.images_thumbs_dir,
            self.backups_dir,
            self.logs_dir,
            self.updates_dir,
        ):
            p.mkdir(parents=True, exist_ok=True)


DEFAULT_DEVICE_CONFIG: dict[str, Any] = {
    "origin_pc_id": "",
    "operator_name": "Store Operator",
    "nas_sync_path": "",
    "theme": "system",
    "auto_check_updates": True,
    "skipped_update_version": "",
}


def load_device_config(settings: Settings) -> dict[str, Any]:
    cfg = dict(DEFAULT_DEVICE_CONFIG)
    if settings.device_config_path.exists():
        try:
            loaded = json.loads(settings.device_config_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                cfg.update(loaded)
        except Exception:
            pass
    changed = False
    if not cfg.get("origin_pc_id"):
        host_tag = os.getenv("COMPUTERNAME") or os.getenv("HOSTNAME") or "PC"
        clean_tag = "".join(ch for ch in host_tag.upper() if ch.isalnum())[:8] or "PC"
        cfg["origin_pc_id"] = f"{clean_tag}-{uuid.uuid4().hex[:6].upper()}"
        changed = True
    env_nas = os.getenv("JNP_NAS_SYNC_PATH", "").strip()
    if env_nas and not cfg.get("nas_sync_path"):
        cfg["nas_sync_path"] = env_nas
        changed = True
    if changed:
        save_device_config(settings, cfg)
    return cfg


def save_device_config(settings: Settings, cfg: dict[str, Any]) -> dict[str, Any]:
    settings.ensure_dirs()
    clean = {
        "origin_pc_id": str(cfg.get("origin_pc_id") or "").strip() or f"PC-{uuid.uuid4().hex[:6].upper()}",
        "operator_name": str(cfg.get("operator_name") or "Store Operator").strip()[:64] or "Store Operator",
        "nas_sync_path": str(cfg.get("nas_sync_path") or "").strip(),
        "theme": cfg.get("theme") if cfg.get("theme") in ("system", "light", "dark") else "system",
        "auto_check_updates": bool(cfg.get("auto_check_updates", True)),
        "skipped_update_version": str(cfg.get("skipped_update_version") or "").strip()[:32],
    }
    tmp = settings.device_config_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(clean, indent=2), encoding="utf-8")
    tmp.replace(settings.device_config_path)
    return clean
