import threading
import pytest
from lab import core,local_models

def test_scan_publication_rolls_back_on_failure(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'catalog.db')
    core.init()
    (tmp_path/'old.gguf').write_bytes(b'bad')
    old=local_models.scan_local(str(tmp_path))['models'][0]
    (tmp_path/'old.gguf').unlink()
    (tmp_path/'new.gguf').write_bytes(b'bad')
    with core.transaction() as c:
        c.execute("""CREATE TRIGGER reject_missing BEFORE UPDATE ON records
                     BEGIN SELECT RAISE(ABORT,'fixture failure'); END""")
    with pytest.raises(Exception,match='fixture failure'):
        local_models.scan_local(str(tmp_path))
    assert core.rows('model')==[old]

def test_partial_scan_does_not_mark_absence(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'catalog.db')
    core.init()
    (tmp_path/'old.gguf').write_bytes(b'bad')
    old=local_models.scan_local(str(tmp_path))['models'][0]
    (tmp_path/'old.gguf').unlink()
    result=local_models.scan_local(str(tmp_path),max_entries=0)
    assert result['truncated']
    assert core.get('model',old['id'])['local_present']

def test_overlapping_scans_serialize_observation_and_publication(monkeypatch):
    entered=threading.Event()
    release=threading.Event()
    second_entered=threading.Event()
    attempted=threading.Event()
    errors=[]
    def scan(directory,budget):
        if directory=='parent':
            entered.set()
            assert release.wait(5)
        else:
            second_entered.set()
        return {}
    def invoke(directory):
        try:
            if directory=='child': attempted.set()
            local_models.scan_local(directory)
        except Exception as exc:
            errors.append(exc)
    monkeypatch.setattr(local_models,'_scan_local',scan)
    a=threading.Thread(target=invoke,args=('parent',),daemon=True)
    b=threading.Thread(target=invoke,args=('child',),daemon=True)
    a.start()
    try:
        assert entered.wait(3)
        b.start()
        assert attempted.wait(3)
        assert not second_entered.wait(.05)
    finally:
        release.set()
        a.join(5)
        if b.ident is not None: b.join(5)
    assert not a.is_alive() and not b.is_alive()
    assert second_entered.is_set() and not errors
