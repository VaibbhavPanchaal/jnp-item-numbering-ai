from launcher import find_free_port, read_lock_port, remove_lock, write_lock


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
