"""Safe image upload storage: magic-byte check, EXIF strip, WebP thumbnail (~50–100 KB),
UUID naming, SHA-256 deduplication hash, and strict path-traversal protection.
"""
from __future__ import annotations

import hashlib
import io
import uuid
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps


class InvalidUploadError(ValueError):
    """Raised when an uploaded image fails security or format validation."""


ALLOWED_FORMATS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


@dataclass(frozen=True)
class StoredImage:
    sha256: str
    orig_rel_path: str
    thumb_rel_path: str
    width: int
    height: int
    thumb_bytes: bytes


def _has_valid_magic_bytes(data: bytes) -> bool:
    if len(data) < 12:
        return False
    # JPEG
    if data[:3] == b"\xff\xd8\xff":
        return True
    # PNG
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return True
    # WebP (RIFF....WEBP)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    return False


def safe_resolve_under(base_dir: Path, rel_path: str) -> Path:
    """Prevent path traversal outside base_dir."""
    if not rel_path or ".." in Path(rel_path).parts or Path(rel_path).is_absolute():
        raise InvalidUploadError("Invalid file path.")
    resolved = (base_dir / rel_path).resolve()
    base_resolved = base_dir.resolve()
    if base_resolved != resolved and base_resolved not in resolved.parents:
        raise InvalidUploadError("Path traversal blocked.")
    return resolved


def validate_and_decode_image(raw_bytes: bytes, max_bytes: int = 10 * 1024 * 1024) -> tuple[Image.Image, str]:
    if not raw_bytes:
        raise InvalidUploadError("Empty image upload.")
    if len(raw_bytes) > max_bytes:
        raise InvalidUploadError(f"Image exceeds max allowed size ({max_bytes // (1024 * 1024)} MB).")
    if not _has_valid_magic_bytes(raw_bytes):
        raise InvalidUploadError("Unsupported or corrupted image format. Upload JPG, PNG, or WebP.")
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        fmt = (img.format or "").upper()
        if fmt not in ALLOWED_FORMATS:
            raise InvalidUploadError(f"Unsupported image format '{fmt}'. Upload JPG, PNG, or WebP.")
        img.load()
        # Apply EXIF orientation before stripping metadata
        img = ImageOps.exif_transpose(img)
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGB")
        elif img.mode == "RGBA":
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[3])
            img = bg
        return img, fmt
    except InvalidUploadError:
        raise
    except Exception as exc:
        raise InvalidUploadError(f"Failed to decode image: {exc}") from exc


def make_clean_jpeg_and_thumb(
    raw_bytes: bytes,
    max_bytes: int = 10 * 1024 * 1024,
    max_orig_px: int = 1600,
    max_thumb_px: int = 512,
) -> tuple[bytes, bytes, int, int, str]:
    """Return EXIF-stripped JPEG bytes, WebP thumb bytes (~50-100KB), width, height, sha256."""
    img, _ = validate_and_decode_image(raw_bytes, max_bytes=max_bytes)

    # Create fresh pixel copy with zero EXIF/GPS/XMP metadata
    clean = Image.new("RGB", img.size)
    clean.paste(img)
    clean.thumbnail((max_orig_px, max_orig_px), Image.Resampling.LANCZOS)
    w, h = clean.size

    orig_buf = io.BytesIO()
    clean.save(orig_buf, format="JPEG", quality=88, optimize=True)
    orig_bytes = orig_buf.getvalue()

    thumb = clean.copy()
    thumb.thumbnail((max_thumb_px, max_thumb_px), Image.Resampling.LANCZOS)
    thumb_buf = io.BytesIO()
    thumb.save(thumb_buf, format="WEBP", quality=75, method=4)
    thumb_bytes = thumb_buf.getvalue()

    sha256 = hashlib.sha256(orig_bytes).hexdigest()
    return orig_bytes, thumb_bytes, w, h, sha256


def save_item_image(
    raw_bytes: bytes,
    data_dir: Path,
    orig_dir: Path,
    thumbs_dir: Path,
    max_bytes: int = 10 * 1024 * 1024,
) -> StoredImage:
    orig_bytes, thumb_bytes, w, h, sha256 = make_clean_jpeg_and_thumb(raw_bytes, max_bytes=max_bytes)
    orig_dir.mkdir(parents=True, exist_ok=True)
    thumbs_dir.mkdir(parents=True, exist_ok=True)

    orig_name = f"{uuid.uuid4().hex}.jpg"
    thumb_name = f"{sha256}.webp"

    orig_path = orig_dir / orig_name
    thumb_path = thumbs_dir / thumb_name
    orig_path.write_bytes(orig_bytes)
    if not thumb_path.exists():
        thumb_path.write_bytes(thumb_bytes)

    return StoredImage(
        sha256=sha256,
        orig_rel_path=str(orig_path.relative_to(data_dir)).replace("\\", "/"),
        thumb_rel_path=str(thumb_path.relative_to(data_dir)).replace("\\", "/"),
        width=w,
        height=h,
        thumb_bytes=thumb_bytes,
    )
