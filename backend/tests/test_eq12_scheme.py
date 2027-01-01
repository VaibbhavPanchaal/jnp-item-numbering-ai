"""Tests for the separate 12-char Machine & Equipment Part Numbering Scheme (EQXX-YYYYY##)."""
from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import connect_db, init_db
from app.main import create_app
from app.models.jnp_code import (
    InvalidJnpCodeError,
    classify_raw_part_no,
    format_eq_part_code,
    normalize_eq_name_code,
    parse_eq_part_code,
    parse_jnp_code,
)
from app.state import AppState


def _make_client(tmp_path):
    settings = Settings(app_root=tmp_path)
    settings.disable_onnx = True
    settings.disable_vlm = True
    state = AppState.create(settings)
    return TestClient(create_app(state)), state


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("JFK50", "JFK50"),
        ("JTH", "J00TH"),
        ("JSC", "J00SC"),
        ("JSCK", "J0SCK"),
        ("THK5", "TH0K5"),
        ("130AP", "130AP"),
        ("OIL40", "OIL40"),
    ],
)
def test_normalize_eq_name_code_zero_padding(raw, expected):
    assert normalize_eq_name_code(raw) == expected


def test_parse_eq12_and_th_dual_meaning():
    tooth = parse_jnp_code("EQTH-J00TH01")
    assert tooth.master_code == "EQ"
    assert tooth.group_code == "TH"
    assert tooth.group_name == "TOOTH"
    assert tooth.spec_code == "J00TH"
    assert tooth.run_no == "01"
    assert tooth.is_official_manual is True
    assert "TOOTH" in tooth.note

    filter_kit = parse_eq_part_code("EQFL-THK5001")
    assert filter_kit.group_code == "FL"
    assert filter_kit.group_name == "FILTER"
    assert "TATA HITACHI" in filter_kit.note

    with pytest.raises(InvalidJnpCodeError):
        format_eq_part_code("ZZ", "OIL40", 1)


def test_classify_raw_part_no_distinguishes_eq12_from_oem_and_swap():
    assert classify_raw_part_no("EQFL-JFK5002", "") == ("OFFICIAL_EQ_12", "EQFL-JFK5002", None, None, False)
    assert classify_raw_part_no("EQHY-OIL4601", "") == ("OFFICIAL_EQ_12", "EQHY-OIL4601", None, None, False)
    assert classify_raw_part_no("", "EQRA-THR2101") == ("UNASSIGNED", None, None, None, True)
    assert classify_raw_part_no("EQZZ-OIL4001", "") == ("LEGACY_NONSTD", None, "EQZZ-OIL4001", None, False)
    assert classify_raw_part_no("12345-678", "") == ("OEM_ONLY", None, None, "12345-678", False)
    assert classify_raw_part_no("EQEXKO21001", "") == ("OFFICIAL_11", "EQEXKO21001", None, None, False)


def test_v3_to_v4_migration_promotes_existing_eq12_items(tmp_path):
    """Regression: existing v3 DBs with old CHECK constraint must rebuild & promote EQXX-YYYYY## rows."""
    db_path = tmp_path / "data" / "items.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    raw = sqlite3.connect(str(db_path))
    raw.execute(
        """CREATE TABLE items (
            id TEXT PRIMARY KEY, erp_id TEXT, part_no TEXT, conflict_code TEXT,
            legacy_part_no TEXT, oem_part_no TEXT, short_name TEXT,
            name TEXT NOT NULL, standardized_name TEXT NOT NULL, normalized_name TEXT NOT NULL,
            master_code TEXT, group_code TEXT, type_code TEXT, spec_code TEXT, run_no TEXT,
            tax_name TEXT, item_type_erp TEXT, item_group_erp TEXT, parent_group_erp TEXT,
            primary_uom TEXT, alt_uoms_json TEXT NOT NULL DEFAULT '[]',
            vat_tax_type TEXT, excise_tax_type TEXT, hsn_code TEXT, purchase_account TEXT,
            raw_erp_row_json TEXT, brand TEXT, attributes_json TEXT NOT NULL DEFAULT '{}',
            ai_caption TEXT,
            record_status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK(record_status IN ('ACTIVE', 'ARCHIVED', 'MERGED')),
            part_no_status TEXT NOT NULL DEFAULT 'UNASSIGNED' CHECK(part_no_status IN ('OFFICIAL_11', 'UNASSIGNED', 'NONMANUAL_11', 'LEGACY_NONSTD', 'OEM_ONLY', 'SYNC_CONFLICT')),
            is_placeholder INTEGER NOT NULL DEFAULT 0, swapped_short_flag INTEGER NOT NULL DEFAULT 0,
            needs_rename_note INTEGER NOT NULL DEFAULT 0, dup_cluster_id TEXT,
            needs_erp_export INTEGER NOT NULL DEFAULT 0, erp_sync_status TEXT NOT NULL DEFAULT 'SYNCED',
            erp_checklist_json TEXT NOT NULL DEFAULT '{}', erp_added_at TEXT, erp_remind_after TEXT,
            is_brand_override INTEGER NOT NULL DEFAULT 0, curated_by_user INTEGER NOT NULL DEFAULT 0,
            merged_into_id TEXT, part_no_assigned_at TEXT, origin_pc_id TEXT, updated_at TEXT NOT NULL,
            deleted_at TEXT, sync_version INTEGER NOT NULL DEFAULT 1
        )"""
    )
    raw.execute(
        """INSERT INTO items(id, erp_id, oem_part_no, name, standardized_name, normalized_name, part_no_status, updated_at)
           VALUES ('eq-1', '2890', 'EQFL-JFK5001', 'JCB FILTER KIT (500HR) Y-12/22', 'JCB FILTER KIT (500HR) Y-12/22', 'JCB FILTER KIT 500HR Y 12 22', 'OEM_ONLY', '2026-10-05T00:00:00Z')"""
    )
    raw.execute(
        """INSERT INTO items(id, erp_id, oem_part_no, name, standardized_name, normalized_name, part_no_status, updated_at)
           VALUES ('oem-1', '9999', '12345-AB', 'REAL OEM PART', 'REAL OEM PART', 'REAL OEM PART', 'OEM_ONLY', '2026-10-05T00:00:00Z')"""
    )
    raw.commit()
    raw.close()

    conn = connect_db(db_path)
    init_db(conn)

    eq_row = conn.execute("SELECT part_no, oem_part_no, part_no_status, numbering_scheme, master_code, group_code, spec_code, run_no FROM items WHERE id='eq-1'").fetchone()
    assert eq_row["part_no"] == "EQFL-JFK5001"
    assert eq_row["oem_part_no"] is None
    assert eq_row["part_no_status"] == "OFFICIAL_EQ_12"
    assert eq_row["numbering_scheme"] == "EQ_12"
    assert (eq_row["master_code"], eq_row["group_code"], eq_row["spec_code"], eq_row["run_no"]) == ("EQ", "FL", "JFK50", "01")

    oem_row = conn.execute("SELECT part_no, oem_part_no, part_no_status FROM items WHERE id='oem-1'").fetchone()
    assert oem_row["part_no"] is None
    assert oem_row["oem_part_no"] == "12345-AB"
    assert oem_row["part_no_status"] == "OEM_ONLY"

    hist = conn.execute("SELECT action FROM item_code_history WHERE item_id='eq-1'").fetchone()
    assert hist and hist["action"] == "EQ12_PROMOTE"
    conn.close()


def test_eq12_api_create_preview_short_name_blank_and_reference_import(tmp_path):
    client, _ = _make_client(tmp_path)

    # Preview read-only
    p = client.get("/api/taxonomy/eq-preview-code?sub=FL&name_code=JFK50").json()
    assert p["code"] == "EQFL-JFK5001"
    assert p["numbering_scheme"] == "EQ_12"

    # Decode both schemes
    d12 = client.get("/api/taxonomy/decode?code=EQFL-THK5001").json()
    assert d12["numbering_scheme"] == "EQ_12"
    assert d12["is_official_manual"] is True
    assert "TATA HITACHI" in d12["note"]

    # Create EQ-12 item WITHOUT short_name -> stays None (A4 locked choice)
    r1 = client.post(
        "/api/items",
        json={
            "name": "JCB FILTER KIT (500HR) Y-12/22",
            "numbering_scheme": "EQ_12",
            "master_code": "EQ",
            "group_code": "FL",
            "eq_name_code": "JFK50",
        },
    )
    assert r1.status_code == 200
    it1 = r1.json()
    assert it1["part_no"] == "EQFL-JFK5001"
    assert it1["part_no_status"] == "OFFICIAL_EQ_12"
    assert it1["numbering_scheme"] == "EQ_12"
    assert it1["short_name"] is None
    assert it1["erp_sync_status"] == "PENDING_ADD"

    # Next item with same code gets run 02
    r2 = client.post(
        "/api/items",
        json={
            "name": "JCB FILTER KIT (500HR) Y-23/24",
            "numbering_scheme": "EQ_12",
            "master_code": "EQ",
            "group_code": "FL",
            "eq_name_code": "JFK50",
            "short_name": "MY-SHORT",
        },
    )
    assert r2.status_code == 200
    assert r2.json()["part_no"] == "EQFL-JFK5002"
    assert r2.json()["short_name"] == "MY-SHORT"

    # Reference catalog reports 61 total, 2 in catalog, 59 missing
    ref = client.get("/api/taxonomy/eq-reference").json()
    assert ref["total_reference"] == 61
    assert ref["in_catalog_count"] == 2
    assert ref["missing_count"] == 59

    # Import missing adds remaining 59 with NULL erp_id & NULL short_name
    imp = client.post("/api/taxonomy/eq-reference/import-missing").json()
    assert imp["imported_count"] == 59
    ref2 = client.get("/api/taxonomy/eq-reference").json()
    assert ref2["in_catalog_count"] == 61
    assert ref2["missing_count"] == 0

    health = client.get("/api/health").json()
    assert health["stats"]["official_eq_12"] == 61
    assert health["stats"]["needs_erp_export"] == 61


def test_eq12_concurrent_allocation_no_duplicate_run_no(tmp_path):
    client, _ = _make_client(tmp_path)

    def create_one(i: int):
        return client.post(
            "/api/items",
            json={
                "name": f"CONCURRENT EQ FILTER {i}",
                "numbering_scheme": "EQ_12",
                "master_code": "EQ",
                "group_code": "FL",
                "eq_name_code": "THXYZ",
            },
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        resps = list(pool.map(create_one, range(10)))

    assert all(r.status_code == 200 for r in resps)
    codes = {r.json()["part_no"] for r in resps}
    assert len(codes) == 10
    assert min(codes) == "EQFL-THXYZ01"
    assert max(codes) == "EQFL-THXYZ10"


def test_v4_to_v5_promotes_approved_live_general_prefixes(tmp_path):
    """Approved live directory prefixes auto-promote from NONMANUAL_11 -> OFFICIAL_11; MTHW stays NONMANUAL_11."""
    from app.db import promote_approved_general_items, utc_now_iso, write_tx

    _, state = _make_client(tmp_path)
    now = utc_now_iso()
    with write_tx(state.conn):
        for iid, leg in [
            ("g-mtpc", "MTPCCS00001"),
            ("g-elea", "ELEAMP02P01"),
            ("g-fulf", "FULFDI00001"),
            ("g-memi", "MEMIHC00001"),
            ("g-mthw", "MTHWNB00001"),
        ]:
            state.conn.execute(
                """INSERT INTO items(id, legacy_part_no, name, standardized_name, normalized_name, part_no_status, numbering_scheme, updated_at)
                   VALUES (?, ?, ?, ?, ?, 'NONMANUAL_11', 'GENERAL_11', ?)""",
                (iid, leg, f"ITEM {iid}", f"ITEM {iid}", f"ITEM {iid}", now),
            )
        promoted = promote_approved_general_items(state.conn)
    assert promoted == 4
    statuses = {
        r["id"]: (r["part_no_status"], r["part_no"])
        for r in state.conn.execute("SELECT id, part_no_status, part_no FROM items").fetchall()
    }
    assert statuses["g-mtpc"] == ("OFFICIAL_11", "MTPCCS00001")
    assert statuses["g-elea"] == ("OFFICIAL_11", "ELEAMP02P01")
    assert statuses["g-fulf"] == ("OFFICIAL_11", "FULFDI00001")
    assert statuses["g-memi"] == ("OFFICIAL_11", "MEMIHC00001")
    assert statuses["g-mthw"] == ("NONMANUAL_11", None)
