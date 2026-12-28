import io

import pytest
from PIL import Image

from app.services.storage import (
    InvalidUploadError,
    safe_resolve_under,
    save_item_image,
)


def _make_jpeg_bytes(size=(320, 240)) -> bytes:
    img = Image.new("RGB", size, (40, 120, 220))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_storage_valid_strip_exif_and_webp_thumb(tmp_path):
    raw = _make_jpeg_bytes((1200, 900))
    stored = save_item_image(
        raw,
        tmp_path,
        tmp_path / "images" / "orig",
        tmp_path / "images" / "thumbs",
    )
    assert stored.orig_rel_path.endswith(".jpg")
    assert stored.thumb_rel_path.endswith(".webp")
    orig_file = tmp_path / stored.orig_rel_path
    thumb_file = tmp_path / stored.thumb_rel_path
    assert orig_file.exists() and thumb_file.exists()
    with Image.open(thumb_file) as th:
        assert th.format == "WEBP"
        assert max(th.size) <= 512
    # Clean JPEG copy has no EXIF tags
    with Image.open(orig_file) as im:
        assert len(im.getexif()) == 0


def test_storage_rejects_bad_magic_oversize_and_traversal(tmp_path):
    with pytest.raises(InvalidUploadError):
        save_item_image(b"MZ\x90\x00not-an-image-exe", tmp_path, tmp_path / "o", tmp_path / "t")
    with pytest.raises(InvalidUploadError):
        save_item_image(b"\xff\xd8\xff" + b"0" * 100, tmp_path, tmp_path / "o", tmp_path / "t", max_bytes=50)
    with pytest.raises(InvalidUploadError):
        safe_resolve_under(tmp_path, "../../etc/passwd")
    with pytest.raises(InvalidUploadError):
        safe_resolve_under(tmp_path, "/etc/passwd")
