from types import SimpleNamespace
from lab import core,local_models

def test_scan_rejects_same_size_wrong_handle_identity(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'catalog.db')
    core.init()
    model=tmp_path/'m.gguf'
    model.write_bytes(b'fixture')
    old=local_models.scan_local(str(tmp_path))['models'][0]
    original=local_models.handle_stat
    def wrong_handle(fd):
        st=original(fd)
        result=SimpleNamespace(**{k:getattr(st,k) for k in
            ('st_dev','st_ino','st_mode','st_size','st_mtime_ns','st_ctime_ns')})
        result.st_ino+=1
        return result
    monkeypatch.setattr(local_models,'handle_stat',wrong_handle)
    result=local_models.scan_local(str(tmp_path))
    assert result['incomplete'] and not result['models']
    assert core.get('model',old['id'])==old

def test_identity_error_is_not_published_as_metadata_error(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'catalog.db')
    core.init()
    (tmp_path/'m.gguf').write_bytes(b'fixture')
    old=local_models.scan_local(str(tmp_path))['models'][0]
    def rejected(fd): raise ValueError('Reparse point refused')
    monkeypatch.setattr(local_models,'handle_stat',rejected)
    result=local_models.scan_local(str(tmp_path))
    assert result['incomplete'] and not result['models']
    assert core.get('model',old['id'])==old
