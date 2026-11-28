import pytest
from unittest.mock import patch
from lab import core,gguf
from lab.local_models import scan_local
from lab.ollama_catalog import read_bounded
from lab.network import strict_metadata_json

def test_malformed_gguf_architecture():
    assert gguf.architecture({'general.architecture':123})['model_type'] is None

@pytest.mark.parametrize('data',[b'{"x":1,"x":2}',b'{"x":NaN}',b'{"x":1e999}'])
def test_registry_strict_json(data):
    with pytest.raises(ValueError): strict_metadata_json(data)

def test_registry_deadline():
    class Reply:
        status_code=200
        def raise_for_status(self): pass
        def iter_content(self,n): yield b'{}'
    with patch('lab.ollama_catalog.time.monotonic',side_effect=[0,2]):
        with pytest.raises(TimeoutError): read_bounded(Reply(),100,1)

def test_local_directory_budget(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'db.sqlite'); core.init()
    for i in range(5): (tmp_path/str(i)).mkdir()
    result=scan_local(str(tmp_path),max_entries=2)
    assert result['truncated']

def test_missing_local_model_reconciliation(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'db.sqlite'); core.init()
    p=tmp_path/'model.gguf'; p.write_bytes(b'bad')
    item=scan_local(str(tmp_path))['models'][0]
    p.unlink()
    scan_local(str(tmp_path))
    assert core.get('model',item['id'])['local_present'] is False
