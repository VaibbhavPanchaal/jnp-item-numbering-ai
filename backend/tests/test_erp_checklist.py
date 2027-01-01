from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.state import AppState


def _make_client(tmp_path):
    settings = Settings(app_root=tmp_path)
    settings.disable_onnx = True
    settings.disable_vlm = True
    state = AppState.create(settings)
    return TestClient(create_app(state)), state


def test_create_item_erp_fields_checklist_and_required_erp_id(tmp_path):
    client, state = _make_client(tmp_path)

    # Create item with full Nway ERP metadata
    r = client.post(
        "/api/items",
        json={
            "name": "UPVC ELBOW 2 INCH",
            "short_name": "ELBOW 2",
            "master_code": "MT",
            "group_code": "PI",
            "type_code": "EL",
            "spec_code": "050",
            "parent_group_erp": "MATERIAL",
            "item_group_erp": "PVC ITEM",
            "item_type_erp": "Component",
            "primary_uom": "NOS",
            "alt_uoms": ["BOX"],
            "hsn_code": "39174000",
            "tax_name": "GST 18%",
            "purchase_account": "PURCHASE ACCOUNT",
            "brand": "ASTRAL",
        },
    )
    assert r.status_code == 200
    created = r.json()
    iid = created["id"]
    assert created["erp_sync_status"] == "PENDING_ADD"
    assert created["needs_erp_export"] is True
    assert created["parent_group_erp"] == "MATERIAL"
    assert created["tax_name"] == "GST 18%"
    assert created["purchase_account"] == "PURCHASE ACCOUNT"

    # Pending endpoint reports new_count=1, overdue_count=0 initially
    pend = client.get("/api/export/pending-ids").json()
    assert pend["count"] == 1
    assert pend["new_count"] == 1
    assert pend["overdue_count"] == 0

    # Save checklist ticks (does NOT clear needs_erp_export)
    cl = client.patch(
        f"/api/items/{iid}/erp-checklist",
        json={"checklist": {"name_copied": True, "part_no_copied": True}},
    ).json()
    assert cl["erp_checklist"]["name_copied"] is True
    assert cl["needs_erp_export"] is True

    # Simulate item aged >24h -> flagged overdue
    old_ts = (datetime.now(timezone.utc) - timedelta(hours=30)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    state.conn.execute("UPDATE items SET updated_at=? WHERE id=?", (old_ts, iid))
    state.conn.commit()
    assert client.get("/api/export/pending-ids").json()["overdue_count"] == 1
    assert client.get("/api/health").json()["stats"]["erp_pending_overdue"] == 1

    # Snooze 1 day clears overdue count
    future_ts = (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()
    client.patch(f"/api/items/{iid}/erp-checklist", json={"remind_after": future_ts})
    assert client.get("/api/export/pending-ids").json()["overdue_count"] == 0

    # Mark added WITHOUT ERP ID on PENDING_ADD MUST return 400 (locked /grill-me rule)
    bad = client.post(f"/api/items/{iid}/mark-erp-added", json={"erp_id": ""})
    assert bad.status_code == 400

    # Mark added WITH ERP ID succeeds, clears reminder & logs ERP_ADDED audit row
    ok = client.post(f"/api/items/{iid}/mark-erp-added", json={"erp_id": "2991"})
    assert ok.status_code == 200
    done = ok.json()
    assert done["erp_id"] == "2991"
    assert done["needs_erp_export"] is False
    assert done["erp_sync_status"] == "ADDED_TO_ERP"
    assert client.get("/api/export/pending-ids").json()["count"] == 0

    hist = client.get(f"/api/items/{iid}").json()["code_history"]
    assert any(h["action"] == "ERP_ADDED" for h in hist)


def test_v2_to_v3_migration_adds_erp_columns_and_index(tmp_path):
    """Regression: existing v2 DBs without erp_sync_status must migrate cleanly."""
    import sqlite3
    from app.db import connect_db, init_db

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
            ai_caption TEXT, record_status TEXT NOT NULL DEFAULT 'ACTIVE',
            part_no_status TEXT NOT NULL DEFAULT 'UNASSIGNED',
            is_placeholder INTEGER NOT NULL DEFAULT 0, swapped_short_flag INTEGER NOT NULL DEFAULT 0,
            needs_rename_note INTEGER NOT NULL DEFAULT 0, dup_cluster_id TEXT,
            needs_erp_export INTEGER NOT NULL DEFAULT 0, is_brand_override INTEGER NOT NULL DEFAULT 0,
            curated_by_user INTEGER NOT NULL DEFAULT 0, merged_into_id TEXT,
            part_no_assigned_at TEXT, origin_pc_id TEXT, updated_at TEXT NOT NULL,
            deleted_at TEXT, sync_version INTEGER NOT NULL DEFAULT 1
        )"""
    )
    raw.execute("CREATE TABLE ai_decisions_log (id TEXT PRIMARY KEY, outcome TEXT NOT NULL, created_at TEXT)")
    raw.execute(
        "INSERT INTO items (id, name, standardized_name, normalized_name, needs_erp_export, updated_at) VALUES ('old-1', 'OLD ITEM', 'OLD ITEM', 'OLD ITEM', 1, '2026-01-01T00:00:00Z')"
    )
    raw.commit()
    raw.close()

    conn = connect_db(db_path)
    init_db(conn)
    row = conn.execute("SELECT erp_sync_status, erp_checklist_json FROM items WHERE id='old-1'").fetchone()
    assert row["erp_sync_status"] == "PENDING_ADD"
    assert row["erp_checklist_json"] == "{}"
    conn.close()


def test_concurrent_reads_do_not_corrupt_sqlite_connection(tmp_path):
    """Regression: concurrent FastAPI threadpool hits sharing state.conn must never 500."""
    from concurrent.futures import ThreadPoolExecutor

    client, _ = _make_client(tmp_path)
    # Seed a few items so list_items + facets + pending-ids do real queries
    for i in range(5):
        client.post(
            "/api/items",
            json={
                "name": f"CONCURRENT TEST BOLT {i}",
                "master_code": "MT",
                "group_code": "CM",
                "type_code": "GN",
                "spec_code": "000",
                "item_group_erp": "HARDWARE",
            },
        )

    endpoints = [
        "/api/items?taxonomy_mode=include_suggested&record_status=ACTIVE&limit=50&offset=0",
        "/api/taxonomy/facets?record_status=ACTIVE",
        "/api/export/pending-ids",
        "/api/health",
        "/api/search/text?q=BOLT&limit=10",
    ]

    def hit(idx: int) -> tuple[str, int]:
        ep = endpoints[idx % len(endpoints)]
        return ep, client.get(ep).status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(hit, range(60)))

    failures = [(ep, code) for ep, code in results if code != 200]
    assert not failures, f"Concurrent requests failed: {failures}"
