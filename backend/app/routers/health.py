from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Request

from app.db import get_meta, is_sqlite_vec_available
from app.version import APP_VERSION, MODELS_VERSION

router = APIRouter(prefix="/api/health", tags=["health"])


@router.get("")
async def get_health(request: Request):
    st = request.app.state.ctx
    conn = st.conn
    stats = conn.execute(
        """SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN record_status = 'ACTIVE' THEN 1 ELSE 0 END) AS active,
            SUM(CASE WHEN record_status = 'ACTIVE' AND part_no_status = 'OFFICIAL_11' THEN 1 ELSE 0 END) AS official_11,
            SUM(CASE WHEN record_status = 'ACTIVE' AND part_no_status = 'OFFICIAL_EQ_12' THEN 1 ELSE 0 END) AS official_eq_12,
            SUM(CASE WHEN record_status = 'ACTIVE' AND part_no_status = 'UNASSIGNED' THEN 1 ELSE 0 END) AS unassigned,
            SUM(CASE WHEN record_status = 'ACTIVE' AND part_no_status = 'NONMANUAL_11' THEN 1 ELSE 0 END) AS nonmanual_11,
            SUM(CASE WHEN record_status = 'ACTIVE' AND part_no_status = 'LEGACY_NONSTD' THEN 1 ELSE 0 END) AS legacy_nonstd,
            SUM(CASE WHEN record_status = 'ACTIVE' AND part_no_status = 'OEM_ONLY' THEN 1 ELSE 0 END) AS oem_only,
            SUM(CASE WHEN record_status = 'ACTIVE' AND part_no_status = 'SYNC_CONFLICT' THEN 1 ELSE 0 END) AS sync_conflicts,
            SUM(CASE WHEN record_status = 'ACTIVE' AND swapped_short_flag = 1 THEN 1 ELSE 0 END) AS swapped,
            SUM(CASE WHEN record_status = 'ACTIVE' AND dup_cluster_id IS NOT NULL THEN 1 ELSE 0 END) AS dup_items,
            SUM(CASE WHEN needs_erp_export = 1 THEN 1 ELSE 0 END) AS needs_erp_export,
            SUM(CASE WHEN is_placeholder = 1 THEN 1 ELSE 0 END) AS placeholders
           FROM items WHERE deleted_at IS NULL"""
    ).fetchone()
    now_dt = datetime.now(timezone.utc)
    cutoff_iso = (now_dt - timedelta(hours=24)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    now_iso = now_dt.isoformat(timespec="milliseconds").replace("+00:00", "Z")
    erp_stats = conn.execute(
        """SELECT
            SUM(CASE WHEN needs_erp_export = 1 AND (erp_sync_status = 'PENDING_ADD' OR erp_id IS NULL OR trim(erp_id) = '') THEN 1 ELSE 0 END) AS pending_new,
            SUM(CASE WHEN needs_erp_export = 1 AND erp_sync_status != 'PENDING_ADD' AND erp_id IS NOT NULL AND trim(erp_id) != '' THEN 1 ELSE 0 END) AS pending_update,
            SUM(CASE WHEN needs_erp_export = 1 AND updated_at < ? AND (erp_remind_after IS NULL OR erp_remind_after <= ?) THEN 1 ELSE 0 END) AS pending_overdue
           FROM items WHERE deleted_at IS NULL""",
        (cutoff_iso, now_iso),
    ).fetchone()
    open_esc = conn.execute("SELECT COUNT(*) FROM escalation_queue WHERE status='OPEN' AND deleted_at IS NULL").fetchone()[0]
    open_dups = conn.execute("SELECT COUNT(*) FROM duplicate_clusters WHERE status='OPEN'").fetchone()[0]
    vlm = await st.llama.get_status()
    has_llama_bin = (st.settings.runtime_dir / "llama-server.exe").exists() or (st.settings.runtime_dir / "llama-server").exists()
    has_gguf = st.settings.models_dir.exists() and any("mmproj" not in p.name.lower() for p in st.settings.models_dir.glob("*.gguf"))
    return {
        "status": "ok",
        "app_version": APP_VERSION,
        "models_version": MODELS_VERSION,
        "device": st.device_config,
        "data_dir": str(st.settings.data_dir),
        "db_path": str(st.settings.db_path),
        "sqlite_vec": is_sqlite_vec_available(),
        "vlm": vlm,
        "llama_assets_present": has_llama_bin and has_gguf,
        "onnx": st.embedder.status(conn),
        "index_job": st.index_job,
        "stats": {
            "total": int(stats["total"] or 0),
            "active": int(stats["active"] or 0),
            "official_11": int(stats["official_11"] or 0),
            "official_eq_12": int(stats["official_eq_12"] or 0),
            "unassigned": int(stats["unassigned"] or 0),
            "nonmanual_11": int(stats["nonmanual_11"] or 0),
            "legacy_nonstd": int(stats["legacy_nonstd"] or 0),
            "oem_only": int(stats["oem_only"] or 0),
            "sync_conflicts": int(stats["sync_conflicts"] or 0),
            "swapped": int(stats["swapped"] or 0),
            "dup_items": int(stats["dup_items"] or 0),
            "dup_clusters": int(open_dups or 0),
            "needs_erp_export": int(stats["needs_erp_export"] or 0),
            "erp_pending_new": int(erp_stats["pending_new"] or 0),
            "erp_pending_update": int(erp_stats["pending_update"] or 0),
            "erp_pending_overdue": int(erp_stats["pending_overdue"] or 0),
            "placeholders": int(stats["placeholders"] or 0),
            "open_escalations": int(open_esc or 0),
            "backfill_total": int(
                (stats["unassigned"] or 0)
                + (stats["nonmanual_11"] or 0)
                + (stats["legacy_nonstd"] or 0)
                + (stats["oem_only"] or 0)
                + (stats["sync_conflicts"] or 0)
            ),
        },
        "last_nas_sync_at": get_meta(conn, "last_nas_sync_at", ""),
        "last_erp_export_at": get_meta(conn, "last_erp_export_at", ""),
        "latency": request.app.state.latency_summary() if hasattr(request.app.state, "latency_summary") else None,
    }


@router.post("/restart-vlm")
async def restart_vlm(request: Request):
    st = request.app.state.ctx
    ok = st.llama.restart()
    return {"restarted": ok, "vlm": await st.llama.get_status()}
