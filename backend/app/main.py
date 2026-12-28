from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import Settings
from app.routers import health, imports, items, search, sync, taxonomy, system
from app.state import AppState


def create_app(state: AppState | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if not hasattr(app.state, "ctx") or app.state.ctx is None:
            app.state.ctx = state or AppState.create(Settings())
        yield
        try:
            app.state.ctx.conn.execute("PRAGMA optimize;")
            app.state.ctx.conn.close()
        except Exception:
            pass

    app = FastAPI(title="JNP AI Item Numbering System", version="1.0.0", lifespan=lifespan)
    if state is not None:
        app.state.ctx = state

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
