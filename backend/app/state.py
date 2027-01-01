"""Shared runtime container for FastAPI app state."""
from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass, field
from typing import Callable

from app.config import Settings, load_device_config
from app.db import connect_db, init_db
from app.services.llama_client import LlamaServerClient
from app.services.onnx_embedder import OnnxEmbedder
from app.services.updater_service import UpdateManager


@dataclass
class AppState:
    settings: Settings
    conn: sqlite3.Connection
    embedder: OnnxEmbedder
    llama: LlamaServerClient
    device_config: dict = field(default_factory=dict)
    last_heartbeat: float = field(default_factory=time.monotonic)
    shutdown_hook: Callable[[], None] | None = None
    index_job: dict = field(default_factory=lambda: {"running": False, "last_result": None})
    updater: UpdateManager = field(default_factory=lambda: UpdateManager(Settings()))

    @classmethod
    def create(
        cls,
        settings: Settings | None = None,
        restart_vlm_hook: Callable[[], bool] | None = None,
        shutdown_hook: Callable[[], None] | None = None,
    ) -> "AppState":
        s = settings or Settings()
        cfg = load_device_config(s)
        conn = connect_db(s.db_path)
        init_db(conn)
        embedder = OnnxEmbedder(s.models_dir, disabled=s.disable_onnx)
        llama = LlamaServerClient(
            base_url=s.llama_server_url,
            model_name=s.vlm_model_name,
            timeout_sec=s.vlm_timeout_sec,
            disabled=s.disable_vlm,
            restart_hook=restart_vlm_hook,
        )
        return cls(
            settings=s,
            conn=conn,
            embedder=embedder,
            llama=llama,
            device_config=cfg,
            shutdown_hook=shutdown_hook,
            updater=UpdateManager(s),
        )
