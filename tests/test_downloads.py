import hashlib
from unittest.mock import patch
import pytest
from lab import core
from lab.downloads import download_model

DATA=b'GGUF fixture payload'
REV='a'*40

@pytest.fixture
def model(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'ROOT',tmp_path)
    monkeypatch.setattr(core,'DB',tmp_path/'test.sqlite')
    core.init()
    return {'id':'hf:fixture/model.gguf','source':'huggingface','revision':REV,'files':[{'name':'model.gguf','size':len(DATA),'sha256':hashlib.sha256(DATA).hexdigest(),'download_url':'https://huggingface.co/fixture/model/resolve/'+REV+'/model.gguf'}]}

class Response:
    url='https://huggingface.co/fixture/model'
    def __init__(self,data,status=200,headers=None):
        self.data=data
        self.status_code=status
        self.headers=headers or {}
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def raise_for_status(self): pass
    def iter_content(self,size): yield self.data

def directory(model):
    root=core.ROOT/'downloads'/core.fingerprint([model['id'],REV])
    root.mkdir(parents=True,exist_ok=True)
    return root

def test_verified_download(model):
    events=[]
    with patch('lab.core.requests.get',return_value=Response(DATA)):
        result=download_model(model,events.append)
    assert result['verified']
    assert (directory(model)/'model.gguf').read_bytes()==DATA
    assert events[-1]['verified']
    assert core.get('model',model['id'])['local_present']
    with patch('lab.core.requests.get') as get:
        assert download_model(model)['verified']
        get.assert_not_called()

def test_resume(model):
    partial=directory(model)/'model.gguf.part'
    partial.write_bytes(DATA[:5])
    with patch('lab.core.requests.get',return_value=Response(DATA[5:],206,{'Content-Range':f'bytes 5-{len(DATA)-1}/{len(DATA)}'})) as get:
        assert download_model(model)['verified']
        assert get.call_args.kwargs['headers']['Range']=='bytes=5-'
    assert not partial.exists()

def test_bad_checksum(model):
    with patch('lab.core.requests.get',return_value=Response(b'x'*len(DATA))):
        with pytest.raises(ValueError,match='checksum'):
            download_model(model)
    assert not (directory(model)/'model.gguf').exists()
    assert (directory(model)/'model.gguf.part').exists()

def test_cancel(model):
    with patch('lab.core.requests.get') as get:
        with pytest.raises(InterruptedError):
            download_model(model,cancel=lambda:True)
        get.assert_not_called()

def test_unpinned_revision(model):
    model['revision']='main'
    with pytest.raises(ValueError,match='Immutable'):
        download_model(model)
