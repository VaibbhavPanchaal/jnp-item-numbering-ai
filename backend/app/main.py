from __future__ import annotations

from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import Settings
from app.routers import health, imports, items, search, sync, taxonomy, system, updates
from app.state import AppState
from app.version import APP_VERSION


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, int(round((pct / 100.0) * (len(ordered) - 1)))))
    return round(ordered[idx], 2)


def create_app(state: AppState | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not hasattr(app.state, "ctx") or app.state.ctx is None:
            app.state.ctx = state or AppState.create(Settings())
        # Silent background update check (only runs when frozen or enabled, never blocks startup)
        if getattr(__import__("sys"), "frozen", False):
            updates.start_background_update_check(app.state.ctx)
        yield
        try:
            app.state.ctx.conn.execute("PRAGMA optimize;")
            app.state.ctx.conn.close()
        except Exception:
            pass

    app = FastAPI(title="JNP AI Item Numbering System", version=APP_VERSION, lifespan=lifespan)
    if state is not None:
        app.state.ctx = state

    # Zero-dependency rolling p50/p95 API latency tracker (last 200 samples)
    latencies: deque[float] = deque(maxlen=200)
    app.state.latency_summary = lambda: {
        "samples": len(latencies),
        "p50_ms": _percentile(list(latencies), 50),
        "p95_ms": _percentile(list(latencies), 95),
    }

    @app.middleware("http")
    async def record_latency(request: Request, call_next):
        if not request.url.path.startswith("/api/") or request.url.path == "/api/heartbeat":
            return await call_next(request)
        t0 = time.perf_counter()
        response = await call_next(request)
        ms = (time.perf_counter() - t0) * 1000.0
        latencies.append(ms)
        response.headers["X-Response-Time-Ms"] = f"{ms:.2f}"
        return response

    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:8000",
            "http://localhost:8000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    for r in (
        health.router,
        items.router,
        search.router,
        taxonomy.router,
        imports.router,
        sync.router,
        system.router,
        updates.router,
    ):
        app.include_router(r)

    ui_dir: Path = (state.settings.ui_dist_dir if state else Settings().ui_dist_dir)
    if ui_dir.exists() and (ui_dir / "index.html").exists():
        assets_dir = ui_dir / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}")
        def spa_fallback(full_path: str):
            if full_path.startswith("api/"):
                from fastapi import HTTPException
                raise HTTPException(status_code=404, detail="API endpoint not found.")
            candidate = (ui_dir / full_path).resolve()
            if ui_dir.resolve() in candidate.parents and candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(ui_dir / "index.html"))

    return app


app = create_app()
