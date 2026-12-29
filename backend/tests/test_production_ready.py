import asyncio
import json
import logging

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import new_uuid, utc_now_iso, write_tx
from app.main import create_app
from app.services.llama_client import LlamaServerClient
from app.services.search_service import rows_to_item_dicts
from app.state import AppState
from launcher import _JsonLogFormatter


def _make_state(tmp_path):
    s = Settings()
    s.data_dir = tmp_path / "data"
    s.db_path = s.data_dir / "items.db"
    s.images_orig_dir = s.data_dir / "images" / "orig"
    s.images_thumbs_dir = s.data_dir / "images" / "thumbs"
    s.backups_dir = s.data_dir / "backups"
    s.logs_dir = s.data_dir / "logs"
    s.device_config_path = s.data_dir / "device.json"
    s.disable_onnx = True
    s.disable_vlm = True
    s.ensure_dirs()
    return AppState.create(s)


def test_rows_to_item_dicts_avoids_n_plus_1(tmp_path):
    st = _make_state(tmp_path)
    now = utc_now_iso()
    with write_tx(st.conn):
        for i in range(20):
            iid = new_uuid()
            st.conn.execute(
                """INSERT INTO items(id, name, standardized_name, normalized_name, record_status, part_no_status, updated_at)
                   VALUES (?, ?, ?, ?, 'ACTIVE', 'UNASSIGNED', ?)""",
                (iid, f"ITEM {i}", f"ITEM {i}", f"ITEM {i}", now),
            )
            st.conn.execute(
                "INSERT INTO item_aliases(id, item_id, alias, source, updated_at) VALUES (?, ?, ?, 'MANUAL', ?)",
                (new_uuid(), iid, f"ALIAS {i}", now),
            )

    rows = st.conn.execute("SELECT * FROM items").fetchall()
    queries = []
    st.conn.set_trace_callback(queries.append)
    try:
        dicts = rows_to_item_dicts(st.conn, rows, include_images=True)
    finally:
        st.conn.set_trace_callback(None)

    assert len(dicts) == 20
    assert all(len(d["aliases"]) == 1 for d in dicts)
    # Only 2 batched SELECT queries (aliases + images) instead of 40 per-row queries!
    assert len(queries) == 2, f"Expected 2 batched queries, got {len(queries)}"


def test_gzip_and_p95_latency_tracking(tmp_path):
    st = _make_state(tmp_path)
    with TestClient(create_app(st)) as c:
        # Hit health multiple times to populate ring buffer
        for _ in range(5):
            r = c.get("/api/health", headers={"Accept-Encoding": "gzip"})
            assert r.status_code == 200
            assert "x-response-time-ms" in {k.lower() for k in r.headers}
        data = c.get("/api/health").json()
        assert data["latency"]["samples"] >= 5
        assert data["latency"]["p95_ms"] >= data["latency"]["p50_ms"]

        # Verify large response compresses with gzip
        tax = c.get("/api/taxonomy", headers={"Accept-Encoding": "gzip"})
        assert tax.status_code == 200
        assert tax.headers.get("content-encoding") == "gzip"


def test_vlm_circuit_breaker_opens_and_resets():
    client = LlamaServerClient(base_url="http://127.0.0.1:1", disabled=False)
    for _ in range(3):
        try:
            asyncio.run(client.analyze_item(query_text="test"))
        except Exception:
            pass
    assert client._is_circuit_open() is True
    status = asyncio.run(client.get_status())
    assert status["state"] == "OFFLINE"
    assert "Cooldown active" in status["detail"]

    client.restart()
    assert client._is_circuit_open() is False


def test_json_log_formatter():
    rec = logging.LogRecord("jnp.test", logging.INFO, "file.py", 1, "hello %s", ("world",), None)
    parsed = json.loads(_JsonLogFormatter().format(rec))
    assert parsed["level"] == "INFO"
    assert parsed["logger"] == "jnp.test"
    assert parsed["msg"] == "hello world"
    assert "ts" in parsed
