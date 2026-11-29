import threading
from unittest.mock import patch
from lab import bench

def test_hot_path_cancellation_never_reads_database():
    stop=threading.Event()
    generation=threading.Event()
    with patch('lab.bench.get',side_effect=AssertionError('Database accessed')):
        for _ in range(10000):
            assert not bench.execution_cancelled(stop,generation)
        generation.set()
        assert bench.execution_cancelled(stop,generation)
        assert not bench.execution_cancelled(stop,threading.Event())
        stop.set()
        assert bench.execution_cancelled(stop,threading.Event())

def test_pause_resume_invalidates_only_previous_execution(monkeypatch):
    record={'id':'j','status':'running','epoch':0}
    old=threading.Event()
    unrelated=threading.Event()
    monkeypatch.setattr(bench,'ACTIVE_CANCEL',{'j':old,'other':unrelated})
    monkeypatch.setattr(bench,'get',lambda kind,id:dict(record))
    monkeypatch.setattr(bench,'put',lambda kind,id,body:record.update(body))
    assert bench.transition('j','pause')['status']=='paused'
    assert old.is_set()
    assert bench.transition('j','resume')['status']=='queued'
    assert old.is_set()
    assert not unrelated.is_set()
    assert record['epoch']==2

def test_failed_persistence_does_not_cancel_active_generation(monkeypatch):
    import pytest
    generation=threading.Event()
    monkeypatch.setattr(bench,'ACTIVE_CANCEL',{'j':generation})
    monkeypatch.setattr(bench,'get',lambda kind,id:{'id':'j','status':'running'})
    with patch('lab.bench.put',side_effect=OSError('database failure')):
        with pytest.raises(OSError):
            bench.transition('j','pause')
    assert not generation.is_set()
