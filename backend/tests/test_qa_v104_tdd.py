"""TDD regression & edge-case tests for v1.0.4 (EQ-12 + live General 14x65 taxonomy)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.db import new_uuid, utc_now_iso, write_tx
from app.main import create_app
from app.services.nas_sync_service import _apply_incoming_records
from app.state import AppState


def _make_client(tmp_path):
    settings = Settings(app_root=tmp_path)
    settings.disable_onnx = True
    settings.disable_vlm = True
    state = AppState.create(settings)
    return TestClient(create_app(state)), state


def test_fix_swap_handles_eq12_code_without_corrupting_segments(tmp_path):
    """BUG #1 regression: fix_swap must parse 12-char EQXX-YYYYY## cleanly & set EQ_12."""
    client, state = _make_client(tmp_path)
    now = utc_now_iso()
    iid = new_uuid()
    with write_tx(state.conn):
        state.conn.execute(
            """INSERT INTO items(
                id, erp_id, part_no, oem_part_no, short_name, name, standardized_name, normalized_name,
                record_status, part_no_status, numbering_scheme, swapped_short_flag, updated_at
            ) VALUES (?, '3001', NULL, 'TH-SUPER210RA', 'EQRA-THR2101', 'TATA HITACHI 210 RADIATOR',
                      'TATA HITACHI 210 RADIATOR', 'TATA HITACHI 210 RADIATOR',
                      'ACTIVE', 'OEM_ONLY', 'GENERAL_11', 1, ?)""",
            (iid, now),
        )

    r = client.post(f"/api/items/{iid}/fix-swap")
    assert r.status_code == 200
    it = r.json()
    assert it["swapped_short_flag"] is False
    assert it["part_no"] == "EQRA-THR2101"
    assert it["short_name"] == "TH-SUPER210RA"
    assert it["part_no_status"] == "OFFICIAL_EQ_12"
    assert it["numbering_scheme"] == "EQ_12"
    assert (it["master_code"], it["group_code"], it["type_code"], it["spec_code"], it["run_no"]) == (
        "EQ", "RA", "TH", "THR21", "01"
    )


def test_nas_sync_handles_eq12_collision_as_sync_conflict(tmp_path):
    """BUG #2 regression: offline EQ-12 collisions across 2 PCs must flag SYNC_CONFLICT, never crash."""
    _, state = _make_client(tmp_path)
    now = "2027-01-01T10:00:00.000Z"
    local_id = new_uuid()
    remote_id = new_uuid()
    with write_tx(state.conn):
        state.conn.execute(
            """INSERT INTO items(
                id, part_no, name, standardized_name, normalized_name,
                master_code, group_code, type_code, spec_code, run_no,
                record_status, part_no_status, numbering_scheme,
                part_no_assigned_at, updated_at
            ) VALUES (?, 'EQFL-JFK5003', 'LOCAL JCB KIT', 'LOCAL JCB KIT', 'LOCAL JCB KIT',
                      'EQ', 'FL', 'JF', 'JFK50', '03',
                      'ACTIVE', 'OFFICIAL_EQ_12', 'EQ_12', ?, ?)""",
            (local_id, now, now),
        )

    later = "2027-01-01T10:05:00.000Z"
    incoming = [
        {
            "table": "items",
            "row": {
                "id": remote_id,
                "part_no": "EQFL-JFK5003",
                "name": "REMOTE JCB KIT",
                "standardized_name": "REMOTE JCB KIT",
                "normalized_name": "REMOTE JCB KIT",
                "master_code": "EQ",
                "group_code": "FL",
                "type_code": "JF",
                "spec_code": "JFK50",
                "run_no": "03",
                "record_status": "ACTIVE",
                "part_no_status": "OFFICIAL_EQ_12",
                "numbering_scheme": "EQ_12",
                "part_no_assigned_at": later,
                "updated_at": later,
            },
        }
    ]
    res = _apply_incoming_records(
        state.conn,
        incoming,
        thumbs_src_dir=None,
        local_thumbs_dir=tmp_path / "data" / "images" / "thumbs",
        local_data_dir=tmp_path / "data",
    )
    assert res["conflicts"] == 1
    assert res["items"] == 1
    rem = state.conn.execute(
        "SELECT part_no, conflict_code, part_no_status FROM items WHERE id=?", (remote_id,)
    ).fetchone()
    assert rem["part_no"] is None
    assert rem["conflict_code"] == "EQFL-JFK5003"
    assert rem["part_no_status"] == "SYNC_CONFLICT"


def test_eq12_edge_cases_idempotency_conflict_and_isolation(tmp_path):
    client, state = _make_client(tmp_path)

    # Whitespace short_name stays None for EQ-12
    r = client.post(
        "/api/items",
        json={
            "name": "JCB HYD OIL TEST",
            "numbering_scheme": "EQ_12",
            "master_code": "EQ",
            "group_code": "HY",
            "eq_name_code": "OIL46",
            "short_name": "   ",
        },
    )
    assert r.status_code == 200
    eq_item = r.json()
    assert eq_item["part_no"] == "EQHY-OIL4601"
    assert eq_item["short_name"] is None

    # Re-assigning without allow_recode MUST return 409 Conflict
    c409 = client.post(
        f"/api/items/{eq_item['id']}/assign-code",
        json={"numbering_scheme": "EQ_12", "master_code": "EQ", "group_code": "HY", "eq_name_code": "OIL46"},
    )
    assert c409.status_code == 409

    # General 11-char EQ-HY (HYVA) coexists with EQ-12 EQHY- (HYDRAULIC) with zero collision
    rg = client.post(
        "/api/items",
        json={
            "name": "HYVA TIPPER 2830",
            "numbering_scheme": "GENERAL_11",
            "master_code": "EQ",
            "group_code": "HY",
            "type_code": "SI",
            "spec_code": "283",
        },
    )
    assert rg.status_code == 200
    assert rg.json()["part_no"] == "EQHYSI28301"
    assert rg.json()["numbering_scheme"] == "GENERAL_11"

    # Import missing twice is 100% idempotent (61 reference parts: 1 already present -> 60 -> 0)
    imp1 = client.post("/api/taxonomy/eq-reference/import-missing").json()
    assert imp1["imported_count"] == 60
    imp2 = client.post("/api/taxonomy/eq-reference/import-missing").json()
    assert imp2["imported_count"] == 0

    # Sequence cap at 99 raises clean 400
    with write_tx(state.conn):
        state.conn.execute(
            "INSERT INTO eq_part_sequences(sub_code, name_code, next_run) VALUES ('FL', 'CAP99', 100)"
        )
    ex = client.post(
        "/api/items",
        json={
            "name": "OVER CAP FILTER",
            "numbering_scheme": "EQ_12",
            "master_code": "EQ",
            "group_code": "FL",
            "eq_name_code": "CAP99",
        },
    )
    assert ex.status_code == 400

    # SQLi / malformed inputs rejected safely
    assert client.get("/api/taxonomy/eq-preview-code?sub=';&name_code=ABC").status_code == 400
    assert client.get("/api/taxonomy/decode?code=../../etc/passwd").status_code == 400
    assert client.get("/api/items?numbering_scheme=';DROP TABLE items;--").json()["total"] == 0


def test_extract_system_prompt_synced_with_both_schemes():
    from app.models.jnp_taxonomy import EQ_PART_SUB_MAP, OFFICIAL_MASTER_MAP
    from app.services.llama_client import EXTRACT_SYSTEM_PROMPT

    assert "FU" in EXTRACT_SYSTEM_PROMPT
    assert "GENERAL_11" in EXTRACT_SYSTEM_PROMPT
    assert "EQ_12" in EXTRACT_SYSTEM_PROMPT
    assert "numbering_scheme" in EXTRACT_SYSTEM_PROMPT
    assert "eq_name_code" in EXTRACT_SYSTEM_PROMPT
    assert "TATA HITACHI" in EXTRACT_SYSTEM_PROMPT and "TOOTH" in EXTRACT_SYSTEM_PROMPT
    for code in OFFICIAL_MASTER_MAP:
        assert code in EXTRACT_SYSTEM_PROMPT
    for sub in EQ_PART_SUB_MAP:
        assert sub in EXTRACT_SYSTEM_PROMPT
