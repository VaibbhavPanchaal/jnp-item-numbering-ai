import sys

import uvicorn

from launcher import ensure_std_streams, find_free_port, read_lock_port, remove_lock, write_lock


def test_launcher_port_and_lockfile(tmp_path):
    port = find_free_port()
    assert 1024 <= port <= 65535

    lock = tmp_path / "app.lock"
    write_lock(lock, port)
    assert lock.exists()
    # Port is not actively listening, so read_lock_port safely returns None
    assert read_lock_port(lock) is None
    remove_lock(lock)
    assert not lock.exists()


def test_windowed_exe_none_streams_do_not_crash_uvicorn(tmp_path, monkeypatch):
    """Regression test for PyInstaller console=False setting sys.stdout/stderr to None."""
    log_path = tmp_path / "logs" / "app.log"
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)

    ensure_std_streams(log_path)
    assert sys.stdout is not None
    assert sys.stderr is not None

    cfg = uvicorn.Config(
        lambda *_: None,
        host="127.0.0.1",
        port=find_free_port(),
        log_level="warning",
        log_config=None,
        use_colors=False,
        access_log=False,
    )
    cfg.configure_logging()
    assert log_path.exists()
