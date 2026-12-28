from pathlib import Path

from app.db import connect_db, init_db, utc_now_iso, write_tx
from app.services.erp_import_service import (
    analyze_erp_records,
    commit_erp_import,
    export_audit_csv_bytes,
    export_nway_xlsx_bytes,
    parse_erp_bytes,
)

SAMPLE_HTML_XLS = """
<html><body><table>
<tr><th>Sr</th><th>ERP ID</th><th>Item Name</th><th>Tax Name</th><th>Item Type</th><th>Item Group</th><th>Item Unit</th><th>Short Name</th><th>Item Part No.</th><th>Vat Tax Type</th><th>Excise Tax Type</th><th>HSN Code</th><th>Parent Group</th><th>Purchase A/c</th></tr>
<tr><td>1</td><td>2795</td><td>UPVC BALL VALVE 1-1/2</td><td>GST 18%</td><td>Material</td><td>PIPE</td><td>NOS</td><td>MTPIBV01501</td><td>BV 015</td><td></td><td></td><td>3917</td><td>MATERIAL</td><td></td></tr>
<tr><td>2</td><td>100</td><td>OPC 53 GRADE CEMENT</td><td>GST 28%</td><td>Material</td><td>CEMENT</td><td>BAG, MTS</td><td>OPC53</td><td>MTCMOP05301</td><td></td><td></td><td>2523</td><td>MATERIAL</td><td></td></tr>
<tr><td>3</td><td>101</td><td>CRACK SEAL</td><td>GST 18%</td><td>Material</td><td>PAINT &amp; COATING</td><td>NOS</td><td>CS</td><td>MTPCCS00001</td><td></td><td></td><td>3214</td><td>MATERIAL</td><td></td></tr>
<tr><td>4</td><td>102</td><td>SEAL KIT</td><td>GST 18%</td><td>Spare</td><td>SPARE &amp; PARTS</td><td>NOS</td><td>SK</td><td>A.444.602.47</td><td></td><td></td><td>8431</td><td>SPARE</td><td></td></tr>
<tr><td>5</td><td>103</td><td>RUBBER RING</td><td>GST 18%</td><td>Material</td><td>PIPE</td><td>NOS</td><td>RR</td><td></td><td></td><td></td><td>4016</td><td>MATERIAL</td><td></td></tr>
<tr><td>6</td><td>889</td><td>EDITABLE ITEM NAME</td><td></td><td></td><td>SAND</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><td>7</td><td>2140</td><td>M S PLATE</td><td></td><td>Material</td><td>STEEL</td><td>KGS</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
<tr><td>8</td><td>2141</td><td>MS PLATE</td><td></td><td>Material</td><td>STEEL</td><td>KGS</td><td></td><td></td><td></td><td></td><td></td><td></td><td></td></tr>
</table></body></html>
""".encode("utf-8")


def test_parse_anomalies_and_smart_merge(tmp_path):
    conn = connect_db(tmp_path / "erp.db")
    init_db(conn)

    recs = parse_erp_bytes("item_list.xls", SAMPLE_HTML_XLS)
    assert len(recs) == 8
    preview = analyze_erp_records(recs, conn=conn)
    assert preview["counts"]["SWAPPED_FLAG"] == 1
    assert preview["counts"]["OFFICIAL_11"] == 1
    assert preview["counts"]["NONMANUAL_11"] == 1
    assert preview["counts"]["OEM_ONLY"] == 1
    assert preview["counts"]["PLACEHOLDER"] == 1
    assert preview["suspected_dup_clusters"] == 1

    res = commit_erp_import(conn, recs, origin_pc_id="PC-TEST", create_backup=False)
    assert res["inserted"] == 8
    ph = conn.execute("SELECT record_status, is_placeholder FROM items WHERE erp_id='889'").fetchone()
    assert ph["record_status"] == "ARCHIVED"
    assert ph["is_placeholder"] == 1

    # Curate ERP 103, then re-import -> Smart Merge must preserve curated code & name!
    with write_tx(conn):
        conn.execute(
            "UPDATE items SET part_no='MTPIRR00001', part_no_status='OFFICIAL_11', standardized_name='RUBBER RING CURATED', curated_by_user=1, needs_erp_export=1, updated_at=? WHERE erp_id='103'",
            (utc_now_iso(),),
        )
    res2 = commit_erp_import(conn, recs, origin_pc_id="PC-TEST", overwrite_curated=False, create_backup=False)
    assert res2["preserved_curated"] == 1
    row = conn.execute("SELECT part_no, standardized_name FROM items WHERE erp_id='103'").fetchone()
    assert row["part_no"] == "MTPIRR00001"
    assert row["standardized_name"] == "RUBBER RING CURATED"

    # Delta XLSX contains only needs_erp_export=1 row; Audit CSV contains all 8
    xlsx_bytes, ids = export_nway_xlsx_bytes(conn, changed_only=True)
    assert len(ids) == 1
    assert len(xlsx_bytes) > 1000
    csv_text = export_audit_csv_bytes(conn).decode("utf-8")
    assert "MTPIRR00001" in csv_text
    assert len(csv_text.strip().splitlines()) == 9  # header + 8
    conn.close()


def test_real_uploaded_item_list619_if_present(tmp_path):
    import os
    raw_path = os.getenv("JNP_SAMPLE_XLS_PATH", "").strip()
    if not raw_path:
        return
    real_xls = Path(raw_path)
    if not real_xls.exists():
        return
    recs = parse_erp_bytes(real_xls.name, real_xls.read_bytes())
    assert len(recs) == 2499
    prev = analyze_erp_records(recs)
    assert prev["counts"]["UNASSIGNED"] == 1901
    assert prev["counts"]["OFFICIAL_11"] == 393
    assert prev["counts"]["NONMANUAL_11"] == 135
    assert prev["counts"]["OEM_ONLY"] == 60
    assert prev["counts"]["SWAPPED_FLAG"] == 3
    assert prev["counts"]["PLACEHOLDER"] == 2
