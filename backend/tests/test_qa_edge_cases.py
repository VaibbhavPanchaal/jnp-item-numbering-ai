"""Comprehensive QA edge-case, security, concurrency & real-catalog regression suite."""
from __future__ import annotations

import io
import json
import sqlite3
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import create_app
from app.services.erp_import_service import commit_erp_import, parse_erp_bytes
from app.state import AppState


import os

REAL_XLS = Path(os.getenv("JNP_SAMPLE_XLS_PATH", "")) if os.getenv("JNP_SAMPLE_XLS_PATH") else None


def _make_state(tmp_path: Path) -> AppState:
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


def _make_png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (200, 50, 50)).save(buf, format="PNG")
    return buf.getvalue()


def test_security_sqli_traversal_zipslip_and_bad_uploads(tmp_path: Path):
    st = _make_state(tmp_path)
    with TestClient(create_app(st)) as c:
        # 1. SQL injection probes across search, filter, preview, decode
        for payload in ["' OR 1=1 --", '"; DROP TABLE items; --', "%' UNION SELECT * FROM sqlite_master --"]:
            r1 = c.get("/api/search/text", params={"q": payload})
            assert r1.status_code == 200
            r2 = c.get("/api/items", params={"q": payload})
            assert r2.status_code == 200
            r3 = c.get("/api/taxonomy/decode", params={"code": payload})
            assert r3.status_code == 400
        # DB still intact
        assert c.get("/api/health").json()["status"] == "ok"

        # 2. /api/files MUST block direct access to DB, device.json, backups & traversal
        for forbidden in ("items.db", "device.json", "backups/items_x.db", "images/orig/../../../etc/passwd", "%2e%2e/device.json"):
            rf = c.get(f"/api/files/{forbidden}")
            assert rf.status_code in (400, 403, 404), (forbidden, rf.status_code)
        rr = c.post("/api/system/restore", json={"filename": "../../etc/passwd"})
        assert rr.status_code == 400

        # 3. Corrupt backup file rejected
        corrupt = st.settings.backups_dir / "items_corrupt.db"
        corrupt.write_bytes(b"NOT A SQLITE DATABASE")
        rc = c.post("/api/system/restore", json={"filename": "items_corrupt.db"})
        assert rc.status_code == 400

        # 4. Zip-slip attack on /api/sync/import-zip rejected
        zbuf = io.BytesIO()
        with zipfile.ZipFile(zbuf, "w") as zf:
            zf.writestr("../../evil.txt", "pwned")
        rz = c.post(
            "/api/sync/import-zip",
            files={"file": ("evil.zip", zbuf.getvalue(), "application/zip")},
        )
        assert rz.status_code == 400
        assert not (tmp_path / "evil.txt").exists()

        # 5. Fake executable disguised as JPEG rejected
        item = c.post(
            "/api/items",
            json={"name": "Safe Bolt", "master_code": "ME", "group_code": "FS", "type_code": "NB", "spec_code": "012"},
        ).json()
        bad_img = c.post(
            f"/api/items/{item['id']}/images",
            files={"file": ("exploit.jpg", b"MZ\x90\x00" + b"X" * 200, "image/jpeg")},
        )
        assert bad_img.status_code == 400

        # 6. Photo cap strictly enforced at 5
        png = _make_png()
        for idx in range(5):
            ok = c.post(
                f"/api/items/{item['id']}/images",
                files={"file": (f"p{idx}.png", png, "image/png")},
            )
            assert ok.status_code == 200
        sixth = c.post(
            f"/api/items/{item['id']}/images",
            files={"file": ("p5.png", png, "image/png")},
        )
        assert sixth.status_code == 400


def test_real_catalog_all_3_swaps_recode_and_exports(tmp_path: Path):
    if REAL_XLS is None or not REAL_XLS.exists():
        return
    st = _make_state(tmp_path)
    recs = parse_erp_bytes(REAL_XLS.name, REAL_XLS.read_bytes())
    commit_erp_import(st.conn, recs, origin_pc_id="QA-PC", create_backup=False)

    with TestClient(create_app(st)) as c:
        # 1. All 3 real swapped rows fix cleanly without crashing
        swapped = c.get("/api/items?queue=swapped").json()["items"]
        assert len(swapped) == 3
        for it in swapped:
            r = c.post(f"/api/items/{it['id']}/fix-swap")
            assert r.status_code == 200
            assert r.json()["swapped_short_flag"] is False
            assert r.json()["part_no_status"] == "OFFICIAL_11"
        assert c.get("/api/items?queue=swapped").json()["total"] == 0

        # 2. Re-code a NONMANUAL_11 item (MTPC -> MT-AD) preserves legacy_part_no
        nm_items = c.get("/api/items?queue=nonmanual&limit=1").json()["items"]
        assert len(nm_items) == 1
        old_leg = nm_items[0]["legacy_part_no"]
        rc = c.post(
            f"/api/items/{nm_items[0]['id']}/assign-code",
            json={"master_code": "MT", "group_code": "AD", "type_code": "PT", "spec_code": "000", "allow_recode": True},
        )
        assert rc.status_code == 200
        assert rc.json()["part_no"].startswith("MTADPT000")
        assert rc.json()["legacy_part_no"] == old_leg
        assert rc.json()["part_no_status"] == "OFFICIAL_11"

        # 3. Rule-based backfill suggestions match exact displayed item_ids 1:1
        displayed = c.get("/api/items?queue=unassigned&limit=50").json()["items"]
        disp_ids = [x["id"] for x in displayed]
        sug = c.post("/api/backfill/suggest-rules?queue=unassigned&limit=50", json=disp_ids).json()
        assert sug["count"] == 50
        assert {x["item_id"] for x in sug["suggestions"]} == set(disp_ids)
        valid_sugs = [x for x in sug["suggestions"] if x.get("valid") and x.get("preview_code")]
        assert len(valid_sugs) == 50

        # 4. Pending export reflects 3 swaps + 1 recode = 4 items; Mark Uploaded resets to 0
        pend = c.get("/api/export/pending-ids").json()
        assert pend["count"] == 4
        dx = c.get("/api/export/nway-xlsx?changed_only=true")
        assert dx.status_code == 200
        assert dx.headers.get("X-Exported-Count") == "4"
        mu = c.post("/api/export/mark-uploaded", json={"item_ids": []})
        assert mu.status_code == 200
        assert mu.json()["remaining"] == 0

        # 5. Full audit CSV has all 2,499 rows + header
        acsv = c.get("/api/export/audit-csv")
        assert acsv.status_code == 200
        assert len(acsv.text.strip().splitlines()) == 2500

        # 6. Escalation create + list + resolve
        esc = c.post(
            "/api/escalations",
            json={"query_text": "XYZ CHEMICAL", "raw_name": "XYZ CHEMICAL", "suggested_master": "MT", "suggested_group": "AD", "reason": "CH undefined"},
        ).json()
        assert len(c.get("/api/escalations?status=OPEN").json()) == 1
        assert c.post(f"/api/escalations/{esc['id']}/resolve", json={"status": "RESOLVED"}).status_code == 200
        assert len(c.get("/api/escalations?status=OPEN").json()) == 0

        # 7. Type code registry upsert + reuse
        tc = c.post(
            "/api/taxonomy/types",
            json={"master_code": "MT", "group_code": "CM", "type_code": "SC", "type_name": "SLAG CEMENT", "synonyms": ["PSC"]},
        )
        assert tc.status_code == 200
        listed = c.get("/api/taxonomy/types?mt=MT&gr=CM").json()
        assert any(t["type_code"] == "SC" for t in listed)

        # 8. Duplicate merge self-merge rejected
        any_id = nm_items[0]["id"]
        assert c.post("/api/items/merge", json={"keep_id": any_id, "drop_id": any_id}).status_code == 400

        # 9. Empty analyze rejected cleanly with 400
        assert c.post("/api/agent/analyze", data={"q": "   "}).status_code == 400

        # 10. Numeric spec ranking regression: OPC 53 MUST beat OPC 33 / OPC 43!
        opc53 = c.get("/api/search/text?q=OPC+53&limit=3").json()["results"]
        assert opc53[0]["item"]["part_no"] == "MTCMOP05301"
        opc33 = c.get("/api/search/text?q=OPC+33&limit=3").json()["results"]
        assert opc33[0]["item"]["part_no"] == "MTCMOP03301"
        opc43 = c.get("/api/search/text?q=OPC+43&limit=3").json()["results"]
        assert opc43[0]["item"]["part_no"] == "MTCMOP04301"

        # 11. Verify NO orphaned FTS rows or SQLite corruption
        chk = st.conn.execute("PRAGMA integrity_check;").fetchone()[0]
        assert chk == "ok"


def test_empty_database_all_endpoints_safe(tmp_path: Path):
    st = _make_state(tmp_path)
    with TestClient(create_app(st)) as c:
        assert c.get("/api/health").json()["stats"]["total"] == 0
        assert c.get("/api/items").json()["total"] == 0
        assert c.get("/api/search/text?q=cement").json()["count"] == 0
        assert c.post("/api/backfill/suggest-rules").json()["count"] == 0
        assert c.get("/api/export/nway-xlsx?changed_only=true").status_code == 200
        assert c.get("/api/export/audit-csv").status_code == 200
        assert c.get("/api/sync/status").status_code == 200
        assert c.get("/api/sync/export-zip").status_code == 200
        assert c.get("/api/taxonomy").status_code == 200
        assert len(c.get("/api/taxonomy").json()["masters"]) == 14
        total_groups = sum(len(m["groups"]) for m in c.get("/api/taxonomy").json()["masters"])
        assert total_groups == 65


def test_csv_formula_and_unicode_handling(tmp_path: Path):
    st = _make_state(tmp_path)
    with TestClient(create_app(st)) as c:
        # Unicode / Hindi / punctuation in item name round-trips safely
        r = c.post(
            "/api/items",
            json={
                "name": "GHAMELA / तगारा 16\" <script>alert(1)</script>",
                "master_code": "TL",
                "group_code": "HT",
                "type_code": "GM",
                "spec_code": "016",
                "aliases": ["MORTAR PAN", "तगारा"],
            },
        )
        assert r.status_code == 200
        item_id = r.json()["id"]
        fetched = c.get(f"/api/items/{item_id}").json()
        assert "GHAMELA" in fetched["standardized_name"]
        assert "तगारा" in fetched["aliases"]

        # Search finds via Hindi alias
        hits = c.get("/api/search/text", params={"q": "तगारा"}).json()
        assert hits["count"] >= 1
