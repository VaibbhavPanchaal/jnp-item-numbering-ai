import numpy as np

from app.db import connect_db, init_db, utc_now_iso, write_tx
from app.services.nas_sync_service import (
    export_sync_zip_bytes,
    import_sync_zip_bytes,
    run_nas_sync,
)
from app.services.onnx_embedder import pack_vec_b64_f16


def _setup_pc(tmp_path, name: str):
    d = tmp_path / name
    data = d / "data"
    thumbs = data / "images" / "thumbs"
    backups = data / "backups"
    thumbs.mkdir(parents=True, exist_ok=True)
    backups.mkdir(parents=True, exist_ok=True)
    conn = connect_db(data / "items.db")
    init_db(conn)
    return conn, data, thumbs, backups


def test_two_pc_nas_sync_with_thumbnail_and_collision(tmp_path):
    nas = tmp_path / "qnap_nas"
    pc_a, data_a, thumbs_a, bkp_a = _setup_pc(tmp_path, "pc_a")
    pc_b, data_b, thumbs_b, bkp_b = _setup_pc(tmp_path, "pc_b")

    # Both PCs assign MTCMOP05301 offline to TWO DIFFERENT items!
    t_early = "2026-12-28T10:00:00.000Z"
    t_late = "2026-12-28T10:05:00.000Z"
    (thumbs_a / "deadbeef.webp").write_bytes(b"RIFF\x00\x00\x00\x00WEBPthumb")
    vec_b64 = pack_vec_b64_f16(np.ones(768, dtype=np.float32) / np.sqrt(768.0))

    with write_tx(pc_a):
        pc_a.execute(
            """INSERT INTO items(id, part_no, name, standardized_name, normalized_name,
               master_code, group_code, type_code, spec_code, run_no,
               record_status, part_no_status, part_no_assigned_at, origin_pc_id, updated_at)
               VALUES ('item-a','MTCMOP05301','OPC 53 A','OPC 53 A','OPC 53 A','MT','CM','OP','053','01',
               'ACTIVE','OFFICIAL_11',?,'PC-A',?)""",
            (t_early, t_early),
        )
        pc_a.execute(
            """INSERT INTO item_images(id, item_id, thumb_path, sha256, is_primary, vec_b64_f16, updated_at)
               VALUES ('img-a','item-a','images/thumbs/deadbeef.webp','deadbeef',1,?,?)""",
            (vec_b64, t_early),
        )

    with write_tx(pc_b):
        pc_b.execute(
            """INSERT INTO items(id, part_no, name, standardized_name, normalized_name,
               master_code, group_code, type_code, spec_code, run_no,
               record_status, part_no_status, part_no_assigned_at, origin_pc_id, updated_at)
               VALUES ('item-b','MTCMOP05301','OPC 53 B','OPC 53 B','OPC 53 B','MT','CM','OP','053','01',
               'ACTIVE','OFFICIAL_11',?,'PC-B',?)""",
            (t_late, t_late),
        )

    # PC-A pushes first
    res_a = run_nas_sync(pc_a, nas_path=nas, origin_pc_id="PC-A", local_data_dir=data_a, local_thumbs_dir=thumbs_a, backups_dir=bkp_a)
    assert res_a["pushed_items"] == 1
    assert res_a["pushed_images"] == 1
    assert (nas / "thumbs" / "deadbeef.webp").exists()

    # PC-B syncs -> detects collision cleanly (item-a assigned earlier wins; item-b flagged SYNC_CONFLICT!)
    res_b = run_nas_sync(pc_b, nas_path=nas, origin_pc_id="PC-B", local_data_dir=data_b, local_thumbs_dir=thumbs_b, backups_dir=bkp_b)
    assert res_b["conflicts"] == 1
    assert (thumbs_b / "deadbeef.webp").exists()
    row_a = pc_b.execute("SELECT part_no, part_no_status FROM items WHERE id='item-a'").fetchone()
    row_b = pc_b.execute("SELECT part_no, conflict_code, part_no_status FROM items WHERE id='item-b'").fetchone()
    assert row_a["part_no"] == "MTCMOP05301"
    assert row_b["part_no"] is None
    assert row_b["conflict_code"] == "MTCMOP05301"
    assert row_b["part_no_status"] == "SYNC_CONFLICT"

    # Offline zip round-trip to PC-C
    zip_bytes, _, cnt = export_sync_zip_bytes(pc_a, origin_pc_id="PC-A", local_thumbs_dir=thumbs_a)
    assert cnt >= 1
    pc_c, data_c, thumbs_c, bkp_c = _setup_pc(tmp_path, "pc_c")
    zres = import_sync_zip_bytes(pc_c, zip_bytes, origin_pc_id="PC-C", local_data_dir=data_c, local_thumbs_dir=thumbs_c, backups_dir=bkp_c)
    assert zres["pulled_items"] == 1
    assert (thumbs_c / "deadbeef.webp").exists()

    pc_a.close()
    pc_b.close()
    pc_c.close()
