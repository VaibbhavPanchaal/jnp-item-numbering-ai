from app.config import Settings
from app.db import connect_db, init_db, rebuild_all_fts, utc_now_iso, write_tx
from app.models.jnp_code import normalize_for_match
from app.services.agent_service import run_stage1
from app.services.onnx_embedder import OnnxEmbedder


def test_agent_5_states(tmp_path):
    s = Settings()
    conn = connect_db(tmp_path / "ag.db")
    init_db(conn)
    emb = OnnxEmbedder(tmp_path / "none", disabled=True)
    now = utc_now_iso()
    with write_tx(conn):
        conn.execute(
            """INSERT INTO items(id, erp_id, part_no, name, standardized_name, normalized_name,
               record_status, part_no_status, updated_at)
               VALUES ('a1','1','MTCMOP05301','OPC 53 GRADE CEMENT','OPC 53 GRADE CEMENT',?, 'ACTIVE','OFFICIAL_11',?)""",
            (normalize_for_match("OPC 53 GRADE CEMENT"), now),
        )
        conn.execute(
            """INSERT INTO items(id, erp_id, part_no, name, standardized_name, normalized_name,
               record_status, part_no_status, updated_at)
               VALUES ('a2','2',NULL,'RUBBER RING 100MM','RUBBER RING 100MM',?, 'ACTIVE','UNASSIGNED',?)""",
            (normalize_for_match("RUBBER RING 100MM"), now),
        )
        rebuild_all_fts(conn)

    assert run_stage1(conn, emb, s, query_text="OPC 53 GRADE CEMENT", images_bytes=[])["outcome"] == "FOUND"
    assert run_stage1(conn, emb, s, query_text="RUBBER RING 100MM", images_bytes=[])["outcome"] == "FOUND_UNNUMBERED"

    # Possible duplicate (partial overlap)
    poss = run_stage1(conn, emb, s, query_text="OPC 43 CEMENT BAG", images_bytes=[])
    assert poss["outcome"] in ("POSSIBLE_DUPLICATE", "NEW_PROPOSAL")

    # Truly new official proposal
    new_res = run_stage1(conn, emb, s, query_text="BACK LOADER JCB 3DX BUCKET PIN", images_bytes=[])
    assert new_res["outcome"] == "NEW_PROPOSAL"
    assert new_res["code_preview"]["code"].startswith("EQBL")

    # Chemical escalates with closest official Manual v1.0 suggestion (MT-AD)
    chem = run_stage1(conn, emb, s, query_text="INDUSTRIAL CHEMICAL SOLVENT Z99", images_bytes=[])
    assert chem["outcome"] == "ESCALATE"
    assert (chem["suggested_master"], chem["suggested_group"]) == ("MT", "AD")
    conn.close()
