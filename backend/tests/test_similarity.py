from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import new_uuid, upsert_item_fts, utc_now_iso, write_tx
from app.main import create_app
from app.state import AppState


def _make_client(tmp_path):
    settings = Settings(app_root=tmp_path)
    settings.disable_onnx = True
    settings.disable_vlm = True
    state = AppState.create(settings)
    app = create_app(state)
    return TestClient(app), state


def _insert_item(conn, *, erp_id: str, name: str, ig: str = "GENERAL ITEMS", pg: str | None = None):
    iid = new_uuid()
    now = utc_now_iso()
    with write_tx(conn):
        conn.execute(
            """INSERT INTO items(
                id, erp_id, name, standardized_name, normalized_name,
                item_group_erp, parent_group_erp, record_status, part_no_status, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 'ACTIVE', 'UNASSIGNED', ?)""",
            (iid, erp_id, name, name.upper(), name.upper(), ig, pg, now),
        )
        upsert_item_fts(conn, iid)
    return iid


def test_functional_similarity_duct_tape_and_plastic_tape(tmp_path):
    client, state = _make_client(tmp_path)
    _insert_item(state.conn, erp_id="101", name="DUCT TAPE 48MM", ig="HARDWARE", pg="MECHANICAL")
    _insert_item(state.conn, erp_id="102", name="ELECTRICAL INSULATION TAPE BLACK", ig="ELECTRICAL ACCESSORIES", pg="ELECTRICAL")

    # Search for PLASTIC TAPE must match DUCT TAPE as FUNCTIONAL (same wrapping/sealing use)
    # and MUST keep ELECTRICAL INSULATION TAPE separate (smart split safety rule!)
    chk = client.post("/api/items/check-similarity", json={"query_text": "PLASTIC TAPE", "item_group_erp": "HARDWARE"}).json()
    matched_ids = [m["erp_id"] for m in chk["matches"]]
    assert "101" in matched_ids
    assert "102" not in matched_ids
    duct = next(m for m in chk["matches"] if m["erp_id"] == "101")
    assert duct["match_type"] == "FUNCTIONAL"
    assert duct["concept_code"] == "ADHESIVE_WRAPPING_TAPE"

    # Full analyze stream flags POSSIBLE_DUPLICATE
    resp = client.post("/api/agent/analyze", data={"q": "PLASTIC TAPE", "use_ai": "false"})
    assert resp.status_code == 200
    assert "POSSIBLE_DUPLICATE" in resp.text
    assert "FUNCTIONAL" in resp.text


def test_functional_similarity_teltonika_and_gps_device_and_alias_learning(tmp_path):
    client, state = _make_client(tmp_path)
    tel_id = _insert_item(state.conn, erp_id="201", name="TELTONIKA FMB920 DEVICE", ig="IT EQUIPMENT", pg="ASSET")

    chk = client.post("/api/items/check-similarity", json={"query_text": "GPS DEVICE"}).json()
    assert len(chk["matches"]) == 1
    assert chk["matches"][0]["item_id"] == tel_id
    assert chk["matches"][0]["concept_code"] == "GPS_TRACKER"

    # 1-click Reuse & Save Alias teaches catalog permanently
    al = client.post(f"/api/items/{tel_id}/add-alias", json={"alias": "GPS DEVICE"}).json()
    assert al["added_alias"] == "GPS DEVICE"
    assert al["already_existed"] is False

    # Future search matches directly via saved alias
    s = client.get("/api/search/text", params={"q": "GPS DEVICE"}).json()
    assert s["count"] >= 1
    assert s["results"][0]["item"]["id"] == tel_id
    assert s["results"][0]["score"] >= 0.90


def test_scan_similar_clusters_and_dismiss_and_custom_concept(tmp_path):
    client, state = _make_client(tmp_path)
    _insert_item(state.conn, erp_id="301", name="DUCT TAPE SILVER", ig="HARDWARE")
    _insert_item(state.conn, erp_id="302", name="PLASTIC TAPE ROLL", ig="HARDWARE")

    scan = client.post("/api/duplicates/scan-similar").json()
    assert scan["clusters_created"] == 1

    dups = client.get("/api/items", params={"queue": "dups"}).json()
    assert dups["total"] == 2
    assert dups["items"][0]["dup_cluster_type"] == "FUNCTIONAL"
    cid = dups["items"][0]["dup_cluster_id"]

    # Dismissing persists so re-scanning doesn't recreate it
    client.patch(f"/api/duplicates/{cid}")
    scan2 = client.post("/api/duplicates/scan-similar").json()
    assert scan2["clusters_created"] == 0

    # Adding a custom concept via API works immediately without restart
    client.post(
        "/api/taxonomy/concepts",
        json={
            "concept_code": "TARPAULIN_SHEET",
            "label": "Waterproof Tarpaulin / Silpaulin Cover",
            "terms": ["TARPAULIN", "SILPAULIN", "TADPATRI"],
            "category_hint": "SF-BC",
            "caution_note": "Check GSM thickness.",
        },
    )
    _insert_item(state.conn, erp_id="401", name="TADPATRI 24X18 FT", ig="GENERAL ITEMS")
    chk = client.post("/api/items/check-similarity", json={"query_text": "SILPAULIN COVER"}).json()
    assert any(m["erp_id"] == "401" for m in chk["matches"])
