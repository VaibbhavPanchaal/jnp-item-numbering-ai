"""In-App Delta (App-Only ~50 MB) Auto-Updater for JNP AI Item Numbering System.

Safety guarantees:
- HTTPS-only domain allowlist (api.github.com, github.com, objects.githubusercontent.com)
- Mandatory SHA-256 verification before extraction
- Strict zip-slip + top-level allowlist (`JNP-ItemNumbering.exe`, `_internal/`, `ui/`, `version.json`)
- Never touches `models/`, `runtime/`, or `data/`
- WAL-safe SQLite snapshot before restarting
- Detached PowerShell helper waits for PID exit, saves rollback copy, swaps app files, rolls back on error
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import urlparse

import httpx

from app.config import Settings
from app.db import backup_database, utc_now_iso
from app.version import APP_VERSION, MODELS_VERSION, UPDATE_REPO

logger = logging.getLogger(__name__)

ALLOWED_DOWNLOAD_HOSTS = frozenset({
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
})
ALLOWED_PATCH_ROOTS = frozenset({
    "JNP-ItemNumbering.exe",
    "version.json",
    "_internal",
    "ui",
})


def parse_semver(version: str) -> tuple[int, ...]:
    raw = (version or "").strip().lstrip("vV")
    nums = [int(p) for p in re.findall(r"\d+", raw)[:4]]
    return tuple(nums) if nums else (0,)


def is_update_available(current: str, remote: str) -> bool:
    c = parse_semver(current)
    r = parse_semver(remote)
    length = max(len(c), len(r))
    return r + (0,) * (length - len(r)) > c + (0,) * (length - len(c))


def is_allowed_download_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return parsed.scheme == "https" and (parsed.hostname or "").lower() in ALLOWED_DOWNLOAD_HOSTS
    except Exception:
        return False


def is_app_dir_writable(app_root: Path) -> bool:
    try:
        app_root.mkdir(parents=True, exist_ok=True)
        probe = app_root / ".jnp_write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _validate_and_extract_patch(zip_path: Path, staging_dir: Path) -> None:
    if staging_dir.exists():
        shutil.rmtree(staging_dir, ignore_errors=True)
    staging_dir.mkdir(parents=True, exist_ok=True)
    staging_resolved = staging_dir.resolve()

    with zipfile.ZipFile(zip_path, "r") as zf:
        for info in zf.infolist():
            norm_name = info.filename.replace("\\", "/")
            if not norm_name or norm_name.endswith("/"):
                continue
            posix = PurePosixPath(norm_name)
            if posix.is_absolute() or ".." in posix.parts:
                raise ValueError(f"Unsafe zip entry blocked: {norm_name}")
            top = posix.parts[0]
            if top not in ALLOWED_PATCH_ROOTS:
                raise ValueError(f"Disallowed entry outside app patch allowlist: {norm_name}")
            dest = (staging_dir / Path(*posix.parts)).resolve()
            if staging_resolved not in dest.parents:
                raise ValueError(f"Zip-slip extraction blocked: {norm_name}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, dest.open("wb") as out:
                shutil.copyfileobj(src, out)

    if not (staging_dir / "JNP-ItemNumbering.exe").exists():
        raise ValueError("Patch archive is missing JNP-ItemNumbering.exe.")
    if not (staging_dir / "ui" / "index.html").exists():
        raise ValueError("Patch archive is missing ui/index.html.")


def verify_file_sha256(path: Path, expected_hex: str) -> bool:
    exp = (expected_hex or "").strip().lower().removeprefix("sha256:")
    if not re.fullmatch(r"[0-9a-f]{64}", exp):
        return False
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower() == exp


def write_apply_script(settings: Settings, target_pid: int, new_version: str) -> Path:
    """Emit detached PowerShell updater script with rollback & data/models protection."""
    updates_dir = settings.updates_dir
    updates_dir.mkdir(parents=True, exist_ok=True)
    script_path = updates_dir / "apply-update.ps1"
    app_dir = str(settings.app_root.resolve())
    staging_dir = str((updates_dir / "staging").resolve())
    rollback_dir = str((updates_dir / "rollback").resolve())
    patch_zip = str((updates_dir / "patch.zip").resolve())
    status_file = str((updates_dir / "update-status.json").resolve())
    exe_path = str((settings.app_root / "JNP-ItemNumbering.exe").resolve())

    def _ps_quote(val: str) -> str:
        return "'" + val.replace("'", "''") + "'"

    script = f"""$ErrorActionPreference = 'Stop'
$AppDir = {_ps_quote(app_dir)}
$Staging = {_ps_quote(staging_dir)}
$Rollback = {_ps_quote(rollback_dir)}
$PatchZip = {_ps_quote(patch_zip)}
$StatusFile = {_ps_quote(status_file)}
$ExePath = {_ps_quote(exe_path)}
$TargetPid = {int(target_pid)}
$NewVersion = {_ps_quote(new_version)}

# 1. Wait for main app process to exit cleanly (up to 15s)
for ($i = 0; $i -lt 30; $i++) {{
    $proc = Get-Process -Id $TargetPid -ErrorAction SilentlyContinue
    if (-not $proc) {{ break }}
    Start-Sleep -Milliseconds 500
}}

# 2. Backup current app files for rollback (NEVER touches data\\, models\\, runtime\\)
if (Test-Path $Rollback) {{ Remove-Item -Recurse -Force $Rollback }}
New-Item -ItemType Directory -Force -Path $Rollback | Out-Null
try {{
    foreach ($item in @('JNP-ItemNumbering.exe', 'version.json', '_internal', 'ui')) {{
        $src = Join-Path $AppDir $item
        if (Test-Path $src) {{
            Copy-Item -Recurse -Force $src (Join-Path $Rollback $item)
        }}
    }}

    # 3. Swap staged app files into place
    foreach ($item in @('JNP-ItemNumbering.exe', 'version.json', '_internal', 'ui')) {{
        $newSrc = Join-Path $Staging $item
        if (Test-Path $newSrc) {{
            $dst = Join-Path $AppDir $item
            if (Test-Path $dst) {{ Remove-Item -Recurse -Force $dst }}
            Move-Item -Force $newSrc $dst
        }}
    }}

    @{{ status = 'updated'; version = $NewVersion; applied_at = (Get-Date).ToUniversalTime().ToString('o') }} |
        ConvertTo-Json | Set-Content -Path $StatusFile -Encoding UTF8

    if (Test-Path $Staging) {{ Remove-Item -Recurse -Force $Staging }}
    if (Test-Path $PatchZip) {{ Remove-Item -Force $PatchZip }}
}} catch {{
    $errMsg = $_.Exception.Message
    try {{
        foreach ($item in @('JNP-ItemNumbering.exe', 'version.json', '_internal', 'ui')) {{
            $bak = Join-Path $Rollback $item
            if (Test-Path $bak) {{
                $dst = Join-Path $AppDir $item
                if (Test-Path $dst) {{ Remove-Item -Recurse -Force $dst }}
                Copy-Item -Recurse -Force $bak $dst
            }}
        }}
    }} catch {{}}
    @{{ status = 'rolled_back'; version = $NewVersion; error = $errMsg; applied_at = (Get-Date).ToUniversalTime().ToString('o') }} |
        ConvertTo-Json | Set-Content -Path $StatusFile -Encoding UTF8
}}

# 4. Relaunch updated (or rolled-back) app
if (Test-Path $ExePath) {{
    Start-Process -FilePath $ExePath -WorkingDirectory $AppDir
}}
"""
    script_path.write_text(script, encoding="utf-8")
    return script_path


class UpdateManager:
    """Tracks background update checks, silent patch downloads, SHA-256 staging, and apply status."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = threading.Lock()
        self.last_check_at: str = ""
        self.last_error: str | None = None
        self.checking: bool = False
        self.available: dict[str, Any] | None = None
        self.download_state: str = "idle"  # idle | downloading | verifying | staged | applying | error
        self.download_error: str | None = None
        self.downloaded_bytes: int = 0
        self.total_bytes: int = 0
        self.staged_version: str | None = None
        self.last_apply_result: dict[str, Any] | None = self._read_apply_result()

    def _read_apply_result(self) -> dict[str, Any] | None:
        sf = self.settings.updates_dir / "update-status.json"
        if not sf.exists():
            return None
        try:
            data = json.loads(sf.read_text(encoding="utf-8"))
            sf.unlink(missing_ok=True)
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def snapshot(self, auto_check_enabled: bool, skipped_version: str) -> dict[str, Any]:
        with self._lock:
            avail = self.available
            show_pill = bool(
                avail
                and avail.get("update_kind") != "none"
                and avail.get("version") != skipped_version
            )
            pct = (
                int(round((self.downloaded_bytes / self.total_bytes) * 100))
                if self.total_bytes > 0
                else 0
            )
            return {
                "current_version": APP_VERSION,
                "models_version": MODELS_VERSION,
                "repo": UPDATE_REPO,
                "is_frozen": bool(getattr(sys, "frozen", False)),
                "app_dir_writable": is_app_dir_writable(self.settings.app_root) if getattr(sys, "frozen", False) else False,
                "auto_check_updates": auto_check_enabled,
                "skipped_update_version": skipped_version,
                "checking": self.checking,
                "last_check_at": self.last_check_at,
                "last_error": self.last_error,
                "available_update": avail,
                "show_notification": show_pill,
                "download_state": self.download_state,
                "download_error": self.download_error,
                "progress_percent": min(100, pct),
                "downloaded_bytes": self.downloaded_bytes,
                "total_bytes": self.total_bytes,
                "staged_version": self.staged_version,
                "last_apply_result": self.last_apply_result,
            }

    def check(self, auto_download: bool = False) -> dict[str, Any] | None:
        with self._lock:
            if self.checking:
                return self.available
            self.checking = True
            self.last_error = None
        try:
            url = f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest"
            with httpx.Client(timeout=10.0, follow_redirects=True) as client:
                r = client.get(url, headers={"Accept": "application/vnd.github+json", "User-Agent": f"JNP-ItemNumbering/{APP_VERSION}"})
                if r.status_code == 404:
                    with self._lock:
                        self.available = None
                        self.last_check_at = utc_now_iso()
                    return None
                r.raise_for_status()
                rel = r.json()

            tag = str(rel.get("tag_name") or "").strip()
            assets = rel.get("assets") or []
            manifest_asset = next((a for a in assets if a.get("name") == "update-manifest.json"), None)
            manifest: dict[str, Any] | None = None
            if manifest_asset and manifest_asset.get("browser_download_url"):
                m_url = str(manifest_asset["browser_download_url"])
                if is_allowed_download_url(m_url):
                    with httpx.Client(timeout=10.0, follow_redirects=True) as client:
                        mr = client.get(m_url, headers={"User-Agent": f"JNP-ItemNumbering/{APP_VERSION}"})
                        mr.raise_for_status()
                        manifest = mr.json()

            remote_ver = str((manifest or {}).get("version") or tag.lstrip("vV")).strip()
            remote_models_ver = int((manifest or {}).get("models_version") or 1)
            full_url = str((manifest or {}).get("full_release_url") or rel.get("html_url") or f"https://github.com/{UPDATE_REPO}/releases/latest")

            if not is_update_available(APP_VERSION, remote_ver):
                with self._lock:
                    self.available = None
                    self.last_check_at = utc_now_iso()
                return None

            if remote_models_ver > MODELS_VERSION or not manifest or not manifest.get("patch_url"):
                info = {
                    "version": remote_ver,
                    "tag": tag or f"v{remote_ver}",
                    "models_version": remote_models_ver,
                    "update_kind": "full_installer_required",
                    "patch_url": None,
                    "patch_sha256": None,
                    "patch_size_bytes": 0,
                    "full_release_url": full_url,
                    "release_notes": str((manifest or {}).get("release_notes") or rel.get("body") or "")[:600],
                    "published_at": str(rel.get("published_at") or ""),
                }
            else:
                info = {
                    "version": remote_ver,
                    "tag": tag or f"v{remote_ver}",
                    "models_version": remote_models_ver,
                    "update_kind": "app_patch",
                    "patch_url": str(manifest.get("patch_url")),
                    "patch_sha256": str(manifest.get("patch_sha256") or ""),
                    "patch_size_bytes": int(manifest.get("patch_size_bytes") or 0),
                    "full_release_url": full_url,
                    "release_notes": str(manifest.get("release_notes") or rel.get("body") or "")[:600],
                    "published_at": str(rel.get("published_at") or ""),
                }

            with self._lock:
                self.available = info
                self.last_check_at = utc_now_iso()

            # Trigger silent background download when frozen Windows app has a writable install folder
            if (
                auto_download
                and info["update_kind"] == "app_patch"
                and getattr(sys, "frozen", False)
                and is_app_dir_writable(self.settings.app_root)
            ):
                self.start_download_async()
            return info
        except Exception as exc:
            with self._lock:
                self.last_error = str(exc)[:180]
                self.last_check_at = utc_now_iso()
            return None
        finally:
            with self._lock:
                self.checking = False

    def start_download_async(self) -> bool:
        with self._lock:
            if not self.available or self.available.get("update_kind") != "app_patch":
                return False
            if self.download_state in ("downloading", "verifying"):
                return False
            if self.download_state == "staged" and self.staged_version == self.available["version"]:
                return False
            manifest = dict(self.available)
            self.download_state = "downloading"
            self.download_error = None
            self.downloaded_bytes = 0
            self.total_bytes = int(manifest.get("patch_size_bytes") or 0)

        def _worker() -> None:
            patch_url = str(manifest.get("patch_url") or "")
            expected_sha = str(manifest.get("patch_sha256") or "")
            new_ver = str(manifest.get("version") or "")
            zip_path = self.settings.updates_dir / "patch.zip"
            staging_dir = self.settings.updates_dir / "staging"
            try:
                if not is_allowed_download_url(patch_url):
                    raise ValueError("Update download URL rejected by security allowlist.")
                self.settings.updates_dir.mkdir(parents=True, exist_ok=True)
                with httpx.stream("GET", patch_url, timeout=180.0, follow_redirects=True) as resp:
                    resp.raise_for_status()
                    hdr_len = int(resp.headers.get("content-length") or 0)
                    if hdr_len > 0:
                        with self._lock:
                            self.total_bytes = hdr_len
                    with zip_path.open("wb") as out:
                        for chunk in resp.iter_bytes(chunk_size=262144):
                            out.write(chunk)
                            with self._lock:
                                self.downloaded_bytes += len(chunk)

                with self._lock:
                    self.download_state = "verifying"
                if not verify_file_sha256(zip_path, expected_sha):
                    zip_path.unlink(missing_ok=True)
                    raise ValueError("SHA-256 checksum mismatch — download deleted for safety.")

                _validate_and_extract_patch(zip_path, staging_dir)
                with self._lock:
                    self.download_state = "staged"
                    self.staged_version = new_ver
            except Exception as exc:
                zip_path.unlink(missing_ok=True)
                with self._lock:
                    self.download_state = "error"
                    self.download_error = str(exc)[:220]

        threading.Thread(target=_worker, daemon=True).start()
        return True

    def apply_staged(self, conn, shutdown_hook) -> dict[str, Any]:
        with self._lock:
            if self.download_state != "staged" or not self.staged_version:
                raise RuntimeError("No verified update is staged yet.")
            if not getattr(sys, "frozen", False):
                raise RuntimeError("Self-update applies only on the installed Windows EXE (dev build: use git pull).")
            if not is_app_dir_writable(self.settings.app_root):
                raise RuntimeError("Install directory is read-only. Re-run installer as Administrator or download full release.")
            new_ver = self.staged_version
            self.download_state = "applying"

        backup_database(conn, self.settings.backups_dir, reason="pre-update", keep=self.settings.max_backups_kept)
        script_path = write_apply_script(self.settings, os.getpid(), new_ver)
        creationflags = (0x00000008 | 0x08000000) if sys.platform == "win32" else 0  # DETACHED_PROCESS | CREATE_NO_WINDOW
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", str(script_path)],
            creationflags=creationflags,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if shutdown_hook:
            threading.Timer(0.5, shutdown_hook).start()
        return {"status": "applying", "version": new_ver}
