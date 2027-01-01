"""Portable Windows / Desktop Launcher for JNP AI Item Numbering System.

Features:
- Single-instance lock (`data/app.lock`) -> 2nd launch opens existing window URL
- Dynamic free loopback ports for FastAPI and bundled `llama-server.exe`
- Spawns single `llama-server.exe` (Qwen3-VL-4B-Instruct) in background (UI opens in <1s)
- Windows Job Object kills child `llama-server.exe` even if launcher crashes
- Opens Edge/WebView2 app-mode window with isolated profile
- Heartbeat watchdog shuts down cleanly after 30s of no browser heartbeat (or Quit button)
"""
from __future__ import annotations

import atexit
import io
import json
import logging
from logging.handlers import RotatingFileHandler
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path

import uvicorn

from app.config import Settings
from app.main import create_app
from app.state import AppState


def find_free_port(host: str = "127.0.0.1") -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((host, 0))
        return int(s.getsockname()[1])


def is_port_open(port: int, host: str = "127.0.0.1") -> bool:
    try:
        with socket.create_connection((host, port), timeout=0.5):
            return True
    except OSError:
        return False


def read_lock_port(lock_path: Path) -> int | None:
    if not lock_path.exists():
        return None
    try:
        data = json.loads(lock_path.read_text(encoding="utf-8"))
        port = int(data.get("port", 0))
        if port > 0 and is_port_open(port):
            return port
    except Exception:
        pass
    return None


def write_lock(lock_path: Path, port: int) -> None:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path.write_text(json.dumps({"pid": os.getpid(), "port": port}), encoding="utf-8")


def remove_lock(lock_path: Path) -> None:
    try:
        if lock_path.exists():
            lock_path.unlink()
    except OSError:
        pass


def open_app_window(url: str, profile_dir: Path) -> None:
    """Open Edge/Chrome in isolated app-mode window; fall back to default browser."""
    profile_dir.mkdir(parents=True, exist_ok=True)
    candidates = []
    if sys.platform == "win32":
        for env_key in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
            base = os.getenv(env_key, "")
            if base:
                candidates.append(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
                candidates.append(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe")
    else:
        for name in ("microsoft-edge", "google-chrome", "chromium"):
            found = shutil.which(name)
            if found:
                candidates.append(Path(found))

    for exe in candidates:
        if exe.exists():
            try:
                subprocess.Popen(
                    [
                        str(exe),
                        f"--app={url}",
                        f"--user-data-dir={profile_dir}",
                        "--no-first-run",
                        "--disable-extensions",
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
            except OSError:
                continue
    webbrowser.open(url)


def _find_llama_assets(settings: Settings) -> tuple[Path | None, Path | None, Path | None]:
    exe_name = "llama-server.exe" if sys.platform == "win32" else "llama-server"
    exe = settings.runtime_dir / exe_name
    if not exe.exists():
        found = shutil.which("llama-server")
        exe = Path(found) if found else None
    model = None
    mmproj = None
    if settings.models_dir.exists():
        for p in sorted(settings.models_dir.glob("*.gguf")):
            low = p.name.lower()
            if "mmproj" in low and mmproj is None:
                mmproj = p
            elif "qwen" in low or "vl" in low or "gemma" in low:
                if "embed" not in low and model is None:
                    model = p
    return exe, model, mmproj


def _attach_windows_job_object(pid: int):
    """Ensure child llama-server.exe dies immediately if launcher.exe crashes on Windows."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return None

        class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_uint64),
                ("WriteOperationCount", ctypes.c_uint64),
                ("OtherOperationCount", ctypes.c_uint64),
                ("ReadTransferCount", ctypes.c_uint64),
                ("WriteTransferCount", ctypes.c_uint64),
                ("OtherTransferCount", ctypes.c_uint64),
            ]

        class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        kernel32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
        proc_handle = kernel32.OpenProcess(0x1F0FFF, False, pid)
        if proc_handle:
            kernel32.AssignProcessToJobObject(job, proc_handle)
            kernel32.CloseHandle(proc_handle)
        return job
    except Exception:
        return None


class LlamaProcessManager:
    def __init__(self, settings: Settings, port: int) -> None:
        self.settings = settings
        self.port = port
        self.proc: subprocess.Popen | None = None
        self._job_handle = None
        self._lock = threading.Lock()

    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def start(self) -> bool:
        if self.settings.disable_vlm:
            return False
        exe, model, mmproj = _find_llama_assets(self.settings)
        if not exe or not model:
            return False
        cmd = [
            str(exe),
            "-m", str(model),
            "--host", "127.0.0.1",
            "--port", str(self.port),
            "-c", "8192",
            "-t", str(max(2, (os.cpu_count() or 4) - 1)),
            "--no-webui",
        ]
        if mmproj:
            cmd.extend(["--mmproj", str(mmproj)])
        log_path = self.settings.logs_dir / "llama-server.log"
        log_file = log_path.open("a", encoding="utf-8")
        creationflags = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW
        logging.info("Starting llama-server: %s", " ".join(cmd))
        with self._lock:
            self.proc = subprocess.Popen(
                cmd,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                creationflags=creationflags,
            )
            self._job_handle = _attach_windows_job_object(self.proc.pid)
        time.sleep(0.4)
        if self.proc.poll() is not None:
            logging.error("llama-server exited immediately with code %s (see llama-server.log)", self.proc.returncode)
            return False
        return True

    def stop(self) -> None:
        with self._lock:
            if self.proc and self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            self.proc = None

    def restart(self) -> bool:
        self.stop()
        return self.start()


def ensure_std_streams(log_path: Path | None = None) -> None:
    """Guard against sys.stdout/sys.stderr being None in PyInstaller console=False builds.

    Without this, uvicorn's DefaultFormatter calls sys.stderr.isatty() and crashes.
    """
    if sys.stdout is not None and sys.stderr is not None:
        return
    stream = None
    if log_path is not None:
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            stream = log_path.open("a", encoding="utf-8", buffering=1)
        except OSError:
            stream = None
    if stream is None:
        stream = io.StringIO()
    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream


def _show_fatal_error(msg: str, log_path: Path) -> None:
    full = f"{msg}\n\nDetails saved to:\n{log_path}"
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, full, "JNP AI Item Numbering — Startup Error", 0x10)
            return
        except Exception:
            pass
    try:
        sys.stderr.write(full + "\n")
    except Exception:
        pass


class _JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps({
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }, ensure_ascii=False)


def main() -> None:
    settings = Settings()
    app_log_path = settings.logs_dir / "app.log"
    ensure_std_streams(app_log_path)
    rot_handler = RotatingFileHandler(
        str(app_log_path),
        maxBytes=5 * 1024 * 1024,  # 5 MB per file
        backupCount=3,
        encoding="utf-8",
    )
    rot_handler.setFormatter(_JsonLogFormatter())
    logging.basicConfig(level=logging.INFO, handlers=[rot_handler], force=True)

    try:
        lock_path = settings.data_dir / "app.lock"
        existing_port = read_lock_port(lock_path)
        if existing_port:
            open_app_window(f"http://127.0.0.1:{existing_port}", settings.data_dir / "webview_profile")
            return

        api_port = find_free_port()
        llm_port = find_free_port()
        llm_mgr = LlamaProcessManager(settings, llm_port)
        stop_event = threading.Event()
        server_ref: dict = {"server": None}

        def graceful_shutdown() -> None:
            stop_event.set()
            llm_mgr.stop()
            remove_lock(lock_path)
            srv = server_ref.get("server")
            if srv is not None:
                srv.should_exit = True

        atexit.register(graceful_shutdown)
        signal.signal(signal.SIGINT, lambda *_: graceful_shutdown())
        signal.signal(signal.SIGTERM, lambda *_: graceful_shutdown())

        state = AppState.create(
            settings=settings,
            restart_vlm_hook=llm_mgr.restart,
            shutdown_hook=graceful_shutdown,
        )
        if llm_mgr.start():
            state.llama.set_base_url(llm_mgr.url())

        app = create_app(state)
        write_lock(lock_path, api_port)

        # log_config=None avoids uvicorn calling sys.stderr.isatty() in windowed EXE builds
        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=api_port,
            log_level="warning",
            log_config=None,
            use_colors=False,
            access_log=False,
        )
        server = uvicorn.Server(config)
        server_ref["server"] = server

        def open_when_ready() -> None:
            for _ in range(40):
                if is_port_open(api_port):
                    open_app_window(f"http://127.0.0.1:{api_port}", settings.data_dir / "webview_profile")
                    return
                time.sleep(0.15)

        def watchdog() -> None:
            # Give the UI 45s to open initially before enforcing heartbeat timeout
            time.sleep(45)
            while not stop_event.is_set():
                if time.monotonic() - state.last_heartbeat > settings.heartbeat_timeout_sec:
                    graceful_shutdown()
                    return
                time.sleep(5)

        threading.Thread(target=open_when_ready, daemon=True).start()
        if os.getenv("JNP_NO_WATCHDOG", "0") != "1":
            threading.Thread(target=watchdog, daemon=True).start()

        try:
            server.run()
        finally:
            graceful_shutdown()
    except Exception as exc:
        logging.error("Fatal startup error:\n%s", traceback.format_exc())
        _show_fatal_error(f"Could not start JNP AI Item Numbering:\n{exc}", app_log_path)
        sys.exit(1)


if __name__ == "__main__":
    main()
