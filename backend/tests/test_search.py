from app.db import connect_db, init_db, rebuild_all_fts, utc_now_iso, write_tx
from app.models.jnp_code import normalize_for_match
from app.services.onnx_embedder import OnnxEmbedder
from app.services.search_service import hybrid_search


def _seed_sample(conn):
    now = utc_now_iso()
    samples = [
        ("id-1", "1001", "MTCMOP05301", None, None, "OPC 53 GRADE CEMENT", "CEMENT", "OFFICIAL_11"),
        ("id-2", "1002", "MEHWLW16501", None, None, "LIFTING WIRE ROPE SLING 16MM X 5M", "HARDWARE", "OFFICIAL_11"),
        ("id-3", "1003", None, None, "A.444.602.47", "HYDRAULIC SEAL KIT", "SPARE & PARTS", "OEM_ONLY"),
        ("id-4", "1004", None, None, None, "MORTAR PAN TAGARA", "HAND TOOL", "UNASSIGNED"),
        ("id-5", "1005", "MTPIUP02501", None, None, "ASTRAL UPVC PIPE 25MM", "PIPE", "OFFICIAL_11"),
        ("id-6", "1006", None, None, None, "ELECTRICAL CONTACTOR 32A", "ELECTRICAL ACCESSORIES", "UNASSIGNED"),
    ]
    with write_tx(conn):
        for iid, erp, pno, leg, oem, name, grp, st in samples:
            conn.execute(
                """INSERT INTO items(id, erp_id, part_no, legacy_part_no, oem_part_no, name,
                   standardized_name, normalized_name, item_group_erp, record_status, part_no_status, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?)""",
                (iid, erp, pno, leg, oem, name, name, normalize_for_match(name), grp, st, now),
            )
        rebuild_all_fts(conn)


def test_typos_aliases_exact_and_brand_diff(tmp_path):
    conn = connect_db(tmp_path / "s.db")
    init_db(conn)
    _seed_sample(conn)
    emb = OnnxEmbedder(tmp_path / "no-models", disabled=True)

    # Exact code & OEM
    assert hybrid_search(conn, emb, query_text="MTCMOP05301")[0]["item"]["erp_id"] == "1001"
    assert hybrid_search(conn, emb, query_text="A.444.602.47")[0]["item"]["erp_id"] == "1003"
    assert hybrid_search(conn, emb, query_text="1001")[0]["item"]["part_no"] == "MTCMOP05301"

    # Typos & Hindi/Gujarati site terms
    assert hybrid_search(conn, emb, query_text="SILING 16MM")[0]["item"]["erp_id"] == "1002"
    assert hybrid_search(conn, emb, query_text="GHAMELA")[0]["item"]["erp_id"] == "1004"
    assert hybrid_search(conn, emb, query_text="CONTECTOR 32A")[0]["item"]["erp_id"] == "1006"

    # Rule 06 brand-only difference detection
    hits = hybrid_search(conn, emb, query_text="SUPREME UPVC PIPE 25MM")
    assert hits[0]["item"]["erp_id"] == "1005"
    assert hits[0]["brand_only_diff"] is True
    conn.close()


def test_explain_query_plan_uses_indexes(tmp_path):
    conn = connect_db(tmp_path / "idx.db")
    init_db(conn)
    _seed_sample(conn)

    def plan_text(sql, params=()):
        return " | ".join(r[3] for r in conn.execute(f"EXPLAIN QUERY PLAN {sql}", params).fetchall())

    # Exact active part_no lookup (covers both OFFICIAL_11 and OFFICIAL_EQ_12)
    p_part = plan_text(
        "SELECT id FROM items WHERE part_no=? AND part_no_status IN ('OFFICIAL_11', 'OFFICIAL_EQ_12') AND record_status='ACTIVE'",
        ("MTCMOP05301",),
    )
    assert "USING INDEX idx_items_active_part_no" in p_part

    # ERP ID lookup
    p_erp = plan_text("SELECT id FROM items WHERE erp_id=?", ("1001",))
    assert "USING INDEX idx_items_erp_id" in p_erp

    # Legacy & OEM lookups also hit B-tree indexes with bound '?'
    p_leg = plan_text("SELECT id FROM items WHERE legacy_part_no=?", ("EQFL-THEOF02",))
    assert "USING INDEX idx_items_legacy_part_no" in p_leg
    p_oem = plan_text("SELECT id FROM items WHERE oem_part_no=?", ("A.444.602.47",))
    assert "USING INDEX idx_items_oem_part_no" in p_oem

    # Unassigned Backfill Queue (uses targeted index; ANALYZE picks idx_items_unassigned without temp sort)
    conn.execute("ANALYZE;")
    p_un = plan_text(
        "SELECT id FROM items WHERE part_no_status='UNASSIGNED' AND record_status='ACTIVE' ORDER BY item_group_erp, name"
    )
    assert "USING INDEX" in p_un
    assert ("idx_items_unassigned" in p_un) or ("idx_items_catalog_filter" in p_un)

    # NAS delta sync updated_at query (matches real query with ORDER BY updated_at)
    p_sync = plan_text("SELECT id FROM items WHERE updated_at > ? ORDER BY updated_at", ("2099-01-01T00:00:00Z",))
    assert "idx_items_updated_at" in p_sync

    # Needs ERP export queue
    p_exp = plan_text("SELECT id FROM items WHERE needs_erp_export=1")
    assert "idx_items_needs_export" in p_exp
    conn.close()
