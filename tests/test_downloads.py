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
    def close(self): pass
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

def test_redirect_rejected_before_network_contact(model):
    with patch('lab.core.requests.get',return_value=Response(b'',302,{'Location':'https://127.0.0.1/private'})) as get:
        with pytest.raises(ValueError,match='Untrusted'):
            download_model(model)
        assert get.call_count==1
        assert get.call_args.kwargs['allow_redirects'] is False

def test_hf_cdn_redirect(model):
    with patch('lab.core.requests.get',side_effect=[Response(b'',302,{'Location':'https://cas-bridge.xethub.hf.co/fixture?signature=abc'}),Response(DATA)]) as get:
        assert download_model(model)['verified']
        assert get.call_count==2

def test_publication_never_overwrites_existing_destination(model):
    root=directory(model)
    def progress(event):
        if event['received']==len(DATA) and not event.get('verified'):
            (root/'model.gguf').write_bytes(b'keep')
    with patch('lab.core.requests.get',return_value=Response(DATA)):
        with pytest.raises(ValueError,match='will not overwrite'):
            download_model(model,progress)
    assert (root/'model.gguf').read_bytes()==b'keep'
    assert (root/'model.gguf.part').read_bytes()==DATA

def test_recover_interrupted_verified_publication(model):
    root=directory(model)
    partial=root/'model.gguf.part'
    final=root/'model.gguf'
    partial.write_bytes(DATA)
    final.hardlink_to(partial)
    with patch('lab.core.requests.get') as get:
        assert download_model(model)['verified']
        get.assert_not_called()
    assert final.read_bytes()==DATA and not partial.exists()
