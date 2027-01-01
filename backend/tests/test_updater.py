from __future__ import annotations

import hashlib
import io
import zipfile

import pytest

from app.config import Settings
from app.services.updater_service import (
    UpdateManager,
    _validate_and_extract_patch,
    is_allowed_download_url,
    is_update_available,
    verify_file_sha256,
    write_apply_script,
)


def test_semver_comparison():
    assert is_update_available("1.0.2", "1.0.3") is True
    assert is_update_available("1.0.9", "1.0.10") is True
    assert is_update_available("v1.0.3", "1.0.3") is False
    assert is_update_available("1.2.0", "1.1.9") is False


def test_download_url_allowlist():
    assert is_allowed_download_url("https://github.com/VaibbhavPanchaal/jnp-item-numbering-ai/releases/download/v1.0.3/JNP-AppPatch-v1.0.3.zip") is True
    assert is_allowed_download_url("https://objects.githubusercontent.com/some/asset") is True
    assert is_allowed_download_url("http://github.com/insecure.zip") is False
    assert is_allowed_download_url("https://evil.example.com/patch.zip") is False


def test_patch_validation_sha256_and_zipslip_rejection(tmp_path):
    # Valid patch archive
    good_zip = tmp_path / "good.zip"
    with zipfile.ZipFile(good_zip, "w") as zf:
        zf.writestr("JNP-ItemNumbering.exe", b"MZ-dummy")
        zf.writestr("ui/index.html", b"<html>ok</html>")
        zf.writestr("_internal/lib.dll", b"dll")
        zf.writestr("version.json", b'{"version":"1.0.3"}')

    digest = hashlib.sha256(good_zip.read_bytes()).hexdigest()
    assert verify_file_sha256(good_zip, digest) is True
    assert verify_file_sha256(good_zip, "0" * 64) is False

    staging = tmp_path / "staging"
    _validate_and_extract_patch(good_zip, staging)
    assert (staging / "JNP-ItemNumbering.exe").exists()
    assert (staging / "ui" / "index.html").exists()

    # Zip-slip archive MUST fail
    bad_slip = tmp_path / "slip.zip"
    with zipfile.ZipFile(bad_slip, "w") as zf:
        zf.writestr("../../data/items.db", b"corrupt")
    with pytest.raises(ValueError):
        _validate_and_extract_patch(bad_slip, staging)

    # Disallowed root (models/) MUST fail
    bad_root = tmp_path / "bad_root.zip"
    with zipfile.ZipFile(bad_root, "w") as zf:
        zf.writestr("models/evil.gguf", b"bad")
    with pytest.raises(ValueError):
        _validate_and_extract_patch(bad_root, staging)


def test_apply_script_protects_data_and_models(tmp_path):
    settings = Settings(app_root=tmp_path)
    script = write_apply_script(settings, target_pid=99999, new_version="1.0.3")
    content = script.read_text(encoding="utf-8")
    assert "$TargetPid = 99999" in content
    assert "Get-Process -Id $TargetPid" in content
    assert "rolled_back" in content
    assert "Start-Process -FilePath $ExePath" in content
    assert "'JNP-ItemNumbering.exe', 'version.json', '_internal', 'ui'" in content
    # Must never remove data, models, or runtime folders
    assert "Remove-Item -Recurse -Force (Join-Path $AppDir 'data')" not in content
    assert "Remove-Item -Recurse -Force (Join-Path $AppDir 'models')" not in content


def test_updater_snapshot_defaults(tmp_path):
    from app.version import APP_VERSION

    settings = Settings(app_root=tmp_path)
    mgr = UpdateManager(settings)
    snap = mgr.snapshot(auto_check_enabled=True, skipped_version="")
    assert snap["current_version"] == APP_VERSION
    assert snap["download_state"] == "idle"
    assert snap["show_notification"] is False
