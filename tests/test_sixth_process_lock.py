import os
import pytest
from lab import process_lock

def test_lock_reusable_and_exclusive(tmp_path,monkeypatch):
    monkeypatch.setattr(process_lock.core,'ROOT',tmp_path)
    with process_lock.data_lock():
        with pytest.raises(RuntimeError):
            with process_lock.data_lock(): pass
    with process_lock.data_lock(): pass

def test_lock_refuses_hardlink(tmp_path,monkeypatch):
    monkeypatch.setattr(process_lock.core,'ROOT',tmp_path)
    target=tmp_path/'target'
    target.write_bytes(b'')
    try: os.link(target,tmp_path/'application.lock')
    except OSError: pytest.skip('hardlink unavailable')
    with pytest.raises(RuntimeError,match='Unsafe'):
        with process_lock.data_lock(): pass
    assert target.read_bytes()==b''

def test_lock_refuses_symlink(tmp_path,monkeypatch):
    monkeypatch.setattr(process_lock.core,'ROOT',tmp_path)
    target=tmp_path/'target'
    target.write_bytes(b'')
    try: (tmp_path/'application.lock').symlink_to(target)
    except OSError: pytest.skip('symlink unavailable')
    with pytest.raises(RuntimeError,match='Unsafe'):
        with process_lock.data_lock(): pass
    assert target.read_bytes()==b''

def test_lock_refuses_directory(tmp_path,monkeypatch):
    monkeypatch.setattr(process_lock.core,'ROOT',tmp_path)
    (tmp_path/'application.lock').mkdir()
    with pytest.raises(RuntimeError,match='Unsafe|Cannot open'):
        with process_lock.data_lock(): pass
