import io

from fastapi.testclient import TestClient
from PIL import Image

from app.config import Settings
from app.main import create_app
from app.state import AppState


def _make_state(tmp_path):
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


def _jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (200, 200), (10, 132, 255)).save(buf, format="JPEG")
    return buf.getvalue()


def test_full_api_lifecycle(tmp_path):
    state = _make_state(tmp_path)
    app = create_app(state)
    with TestClient(app) as client:
        # 1. Health
        h = client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"

        # 2. Preview code (read-only)
        p = client.get("/api/taxonomy/preview-code?mt=MT&gr=CM&tp=OP&spec=053")
        assert p.status_code == 200
        assert p.json()["code"] == "MTCMOP05301"

        # 3. Create item
        c = client.post(
            "/api/items",
            json={"name": "OPC 53 Grade Cement", "master_code": "MT", "group_code": "CM", "type_code": "OP", "spec_code": "053"},
        )
        assert c.status_code == 200
        item_id = c.json()["id"]
        assert c.json()["part_no"] == "MTCMOP05301"

        # 4. Brand override without reason must be rejected
        bad = client.post(
            "/api/items",
            json={"name": "Ultratech OPC 53", "master_code": "MT", "group_code": "CM", "type_code": "OP", "spec_code": "053", "brand_override": True},
        )
        assert bad.status_code == 400

        # 5. Brand override with reason succeeds
        good = client.post(
            "/api/items",
            json={
                "name": "Ultratech OPC 53",
                "master_code": "MT",
                "group_code": "CM",
                "type_code": "OP",
                "spec_code": "053",
                "brand_override": True,
                "override_reason": "Tender specifies Ultratech only",
            },
        )
        assert good.status_code == 200
        assert good.json()["part_no"] == "MTCMOP05302"

        # 6. Upload photo + set primary + serve file safely
        up = client.post(
            f"/api/items/{item_id}/images",
            files={"file": ("bag.jpg", _jpeg_bytes(), "image/jpeg")},
        )
        assert up.status_code == 200
        thumb_url = up.json()["thumb_url"]
        img_id = up.json()["id"]
        assert client.get(thumb_url).status_code == 200
        assert client.patch(f"/api/items/{item_id}/images/{img_id}/primary").status_code == 200
        assert client.delete(f"/api/items/{item_id}/images/{img_id}").status_code == 200

        # 7. SSE two-stage Analyze returns stage1 + stage2 skipped cleanly
        an = client.post("/api/agent/analyze", data={"q": "OPC 53 GRADE CEMENT", "use_ai": "true"})
        assert an.status_code == 200
        assert "event: stage1" in an.text
        assert "FOUND" in an.text
        assert "event: stage2" in an.text

        # 8. Merge duplicate
        mg = client.post("/api/items/merge", json={"keep_id": item_id, "drop_id": good.json()["id"]})
        assert mg.status_code == 200
        assert "ULTRATECH OPC 53" in mg.json()["aliases"]

        # 9. WAL-safe backup & restore
        bk = client.post("/api/system/backup")
        assert bk.status_code == 200
        snap = bk.json()["created"]
        rs = client.post("/api/system/restore", json={"filename": snap})
        assert rs.status_code == 200
        assert rs.json()["restored_from"] == snap
