from __future__ import annotations

import io
import json

from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.db import new_uuid, upsert_item_fts, utc_now_iso, write_tx
from app.main import create_app
from app.services.llama_client import _extract_json_object
from app.state import AppState


def _make_client(tmp_path):
    settings = Settings(app_root=tmp_path)
    settings.disable_onnx = True
    settings.disable_vlm = True
    state = AppState.create(settings)
    app = create_app(state)
    return TestClient(app), state


def _insert_item(conn, *, erp_id, name, short_name=None, part_no=None, status="UNASSIGNED", mt=None, gr=None, pg=None, ig=None, itype=None, swapped=0, placeholder=0, rec_status="ACTIVE"):
    iid = new_uuid()
    now = utc_now_iso()
    with write_tx(conn):
        conn.execute(
            """INSERT INTO items(
                id, erp_id, part_no, short_name, name, standardized_name, normalized_name,
                master_code, group_code, parent_group_erp, item_group_erp, item_type_erp,
                record_status, part_no_status, swapped_short_flag, is_placeholder, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                iid, erp_id, part_no, short_name, name, name.upper(), name.upper(),
                mt, gr, pg, ig, itype, rec_status, status, swapped, placeholder, now,
            ),
        )
        upsert_item_fts(conn, iid)
    return iid


def test_pipe_short_name_no_exact_hijack(tmp_path):
    client, state = _make_client(tmp_path)
    _insert_item(state.conn, erp_id="3", name="BOTTOM 4*2 PIPE+3*1.5", short_name="PIPE", ig="STEEL PIPE", pg="MATERIAL")
    _insert_item(state.conn, erp_id="10", name="MS PIPE 50MM", ig="STEEL PIPE", pg="MATERIAL")

    res = client.get("/api/search/text", params={"q": "PIPE"}).json()
    assert res["count"] >= 2
    top = res["results"][0]
    assert top["match_reason"] != "EXACT", "Generic short_name must not hijack as 100% EXACT"
    assert top["score"] < 0.99


def test_decimal_query_does_not_match_integer_15(tmp_path):
    client, state = _make_client(tmp_path)
    _insert_item(state.conn, erp_id="1", name="UPVC ELBOW 1.5 INCH", ig="PVC ITEM", pg="MATERIAL")
    _insert_item(state.conn, erp_id="2", name="M-15(G) CONCRETE", ig="RMC ITEM", pg="MATERIAL")

    res = client.get("/api/search/text", params={"q": "1.5"}).json()
    assert res["count"] >= 1
    assert res["results"][0]["item"]["erp_id"] == "1"


def test_catalog_multiword_and_subcategory_filters(tmp_path):
    client, state = _make_client(tmp_path)
    _insert_item(state.conn, erp_id="1", name="OPC 53 GRADE CEMENT", part_no="MTCMOP05301", status="OFFICIAL_11", mt="MT", gr="CM", pg="MATERIAL", ig="CEMENT", itype="Raw Material")
    _insert_item(state.conn, erp_id="2", name="PPC CEMENT BAG", status="UNASSIGNED", pg="MATERIAL", ig="CEMENT", itype="Raw Material")
    _insert_item(state.conn, erp_id="3", name="STEEL BOLT M12", status="UNASSIGNED", pg=None, ig="HARDWARE", itype="Component")
    _insert_item(state.conn, erp_id="4", name="EDITABLE ITEM NAME", status="UNASSIGNED", placeholder=1, rec_status="ARCHIVED", ig="OTHER")

    # Multi-word reordered query
    r_q = client.get("/api/items", params={"q": "53 OPC"}).json()
    assert r_q["total"] == 1
    assert r_q["items"][0]["erp_id"] == "1"

    # Default taxonomy_mode='include_suggested' shows Official + ERP-suggested unnumbered
    r_sug = client.get("/api/items", params={"master_code": "MT", "group_code": "CM"}).json()
    assert r_sug["total"] == 2
    sources = {it["erp_id"]: it["match_source"] for it in r_sug["items"]}
    assert sources == {"1": "OFFICIAL", "2": "SUGGESTED"}

    # Strict official mode reports suggested_unnumbered_count=1
    r_off = client.get("/api/items", params={"master_code": "MT", "group_code": "CM", "taxonomy_mode": "official"}).json()
    assert r_off["total"] == 1
    assert r_off["suggested_unnumbered_count"] == 1

    # __NONE__ parent group filter + ERP sub-category
    r_none = client.get("/api/items", params={"parent_group_erp": "__NONE__"}).json()
    assert r_none["total"] == 1
    assert r_none["items"][0]["erp_id"] == "3"

    # Placeholder filter across ALL lifecycle statuses
    r_ph = client.get("/api/items", params={"is_placeholder": "true", "record_status": "ALL"}).json()
    assert r_ph["total"] == 1
    assert r_ph["items"][0]["erp_id"] == "4"

    # Facets endpoint returns accurate counts
    fac = client.get("/api/taxonomy/facets").json()
    mt_fac = next(m for m in fac["masters"] if m["code"] == "MT")
    assert mt_fac["official_count"] == 1
    assert mt_fac["suggested_count"] == 1
    assert mt_fac["total_count"] == 2
    assert any(p["value"] == "__NONE__" and p["item_count"] == 1 for p in fac["parent_groups"])


def test_agent_photo_surfaces_stage2_detail_and_no_422_on_empty_filename(tmp_path):
    client, _ = _make_client(tmp_path)
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (120, 140, 160)).save(buf, format="PNG")
    raw_png = buf.getvalue()

    # Named blob upload (matches frontend client.ts fallback naming)
    resp = client.post(
        "/api/agent/analyze",
        data={"q": "", "use_ai": "true"},
        files=[("files", ("paste.png", raw_png, "image/png"))],
    )
    assert resp.status_code == 200
    body = resp.text
    assert "event: stage1" in body
    assert "event: stage2" in body
    for blk in body.split("\n\n"):
        if "event: stage2" in blk:
            data_line = [ln[5:].strip() for ln in blk.splitlines() if ln.startswith("data:")][0]
            s2 = json.loads(data_line)
            assert s2["skipped"] is True
            assert s2["reason"] == "VLM_OFFLINE"
            assert "0 catalog photos indexed" in s2["detail"]

    # Empty filename must return clean 400 (never FastAPI 422)
    r_empty = client.post(
        "/api/agent/analyze",
        data={"q": "", "use_ai": "true"},
        files=[("files", ("", raw_png, "image/png"))],
    )
    assert r_empty.status_code in (200, 400)


def test_extract_json_strips_think_tags():
    raw = '<think>considering the item label...</think>\n```json\n{"raw_name": "GPS TRACKER", "suggested_master": "AS"}\n```'
    obj = _extract_json_object(raw)
    assert obj["raw_name"] == "GPS TRACKER"


def test_rebuild_index_endpoint_and_fts_parent_category(tmp_path):
    client, state = _make_client(tmp_path)
    _insert_item(state.conn, erp_id="99", name="SWITCH GEAR BOX", pg="ELECTRICAL", ig="ELECTRICAL ACCESSORIES")
    res = client.post("/api/system/rebuild-index").json()
    assert res["fts_indexed"] == 1
    search = client.get("/api/search/text", params={"q": "ELECTRICAL"}).json()
    assert search["count"] >= 1
    assert search["results"][0]["item"]["erp_id"] == "99"
