import pytest
from lab import core,local_models

def test_entry_budget_limits_iteration(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'catalog.db')
    core.init()
    for i in range(30): (tmp_path/str(i)).mkdir()
    original=local_models.os.scandir
    seen=[]
    class Counted:
        def __init__(self,p): self.inner=original(p)
        def __enter__(self): return self
        def __exit__(self,*args): self.inner.close()
        def __iter__(self):
            for entry in self.inner:
                seen.append(entry.name)
                yield entry
    monkeypatch.setattr(local_models.os,'scandir',Counted)
    result=local_models.scan_local(str(tmp_path),max_entries=3)
    assert result['truncated'] and result['scanned_entries']==3
    assert len(seen)==4

def test_model_changed_during_metadata_parse(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'catalog.db')
    core.init()
    model=tmp_path/'m.gguf'
    model.write_bytes(b'first')
    old=local_models.scan_local(str(tmp_path))['models'][0]
    def changed(data):
        model.write_bytes(b'changed size')
        return {},False
    monkeypatch.setattr(local_models,'parse_prefix',changed)
    result=local_models.scan_local(str(tmp_path))
    assert result['incomplete'] and result['models']==[]
    assert core.get('model',old['id'])==old

def test_directory_change_preserves_absence_evidence(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'catalog.db')
    core.init()
    oldpath=tmp_path/'old.gguf'
    oldpath.write_bytes(b'old')
    old=local_models.scan_local(str(tmp_path))['models'][0]
    oldpath.unlink()
    (tmp_path/'new.gguf').write_bytes(b'new')
    def changed(data):
        (tmp_path/'unobserved.gguf').write_bytes(b'other')
        return {},False
    monkeypatch.setattr(local_models,'parse_prefix',changed)
    result=local_models.scan_local(str(tmp_path))
    assert result['incomplete']
    assert core.get('model',old['id'])['local_present']

@pytest.mark.parametrize('budget',[-1,True,1.5])
def test_invalid_entry_budget(tmp_path,budget):
    with pytest.raises(ValueError,match='budget'):
        local_models.scan_local(str(tmp_path),budget)
