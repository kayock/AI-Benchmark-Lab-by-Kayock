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
    # Membership must detect changes even with unchanged directory timestamps.
    original=local_models.unchanged
    monkeypatch.setattr(local_models,'unchanged',lambda p,st: True if p.is_dir() else original(p,st))
    result=local_models.scan_local(str(tmp_path))
    assert result['incomplete']
    assert core.get('model',old['id'])['local_present']

@pytest.mark.parametrize('budget',[-1,True,1.5])
def test_invalid_entry_budget(tmp_path,budget):
    with pytest.raises(ValueError,match='budget'):
        local_models.scan_local(str(tmp_path),budget)

def test_scan_does_not_use_directory_entry_stat_as_file_identity(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'catalog.db')
    core.init()
    (tmp_path/'m.gguf').write_bytes(b'fixture')
    original=local_models.os.scandir
    class Entry:
        def __init__(self,entry):
            self.entry=entry
        def __getattr__(self,key):
            return getattr(self.entry,key)
        def stat(self,*args,**kwargs):
            raise AssertionError('Directory-entry stat is not reliable file identity')
    class Entries:
        def __init__(self,path): self.inner=original(path)
        def __enter__(self): return self
        def __exit__(self,*args): self.inner.close()
        def __iter__(self):
            for entry in self.inner: yield Entry(entry)
    monkeypatch.setattr(local_models.os,'scandir',Entries)
    result=local_models.scan_local(str(tmp_path))
    assert len(result['models'])==1
    assert not result['incomplete']
    assert result['models'][0]['local_present']

def test_directory_membership_recheck_is_bounded(tmp_path):
    (tmp_path/'a').touch()
    assert local_models.same_directory_entries(tmp_path,{'a'})
    assert not local_models.same_directory_entries(tmp_path,{'b'})
    assert not local_models.same_directory_entries(tmp_path,set())
    assert not local_models.same_directory_entries(tmp_path,{'a','b'})

def test_windows_cross_interface_stat_precision():
    from types import SimpleNamespace
    import stat
    expected=SimpleNamespace(st_dev=1,st_ino=123,st_mode=stat.S_IFREG|0o600,st_size=5,st_mtime_ns=123456789,st_ctime_ns=987654321)
    observed=SimpleNamespace(st_dev=0,st_ino=123,st_mode=stat.S_IFREG|0o666,st_size=5,st_mtime_ns=123456700,st_ctime_ns=987654300)
    assert local_models.handle_matches(observed,expected,windows=True)
    assert not local_models.handle_matches(observed,expected,windows=False)
    observed.st_ino=124
    assert not local_models.handle_matches(observed,expected,windows=True)
    observed.st_ino=123
    observed.st_size=6
    assert not local_models.handle_matches(observed,expected,windows=True)
