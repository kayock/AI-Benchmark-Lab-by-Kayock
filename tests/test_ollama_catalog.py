
import hashlib
import json
from unittest.mock import patch
import pytest
from lab import core
from lab.ollama_catalog import lookup

class Reply:
    def __init__(self,data,status=200):
        self.data=data; self.status_code=status
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def raise_for_status(self): pass
    def iter_content(self,size): yield self.data

def fixture():
    config=json.dumps({'model_family':'qwen','model_type':'8B','file_type':'Q4_K_M'}).encode()
    manifest=json.dumps({'config':{'digest':'sha256:'+hashlib.sha256(config).hexdigest(),'size':len(config)},'layers':[{'mediaType':'application/vnd.ollama.image.model','size':123,'digest':'sha256:'+'a'*64}]}).encode()
    return manifest,config

def test_registry_lookup_exact_metadata():
    manifest,config=fixture()
    with patch('lab.core.requests.get',side_effect=[Reply(manifest),Reply(config)]) as get,patch('lab.core.put') as put:
        item=lookup('qwen3:8b')
        assert item['size']==123 and item['quantization']=='Q4_K_M'
        assert item['parameters'] is None and item['parameter_label']=='8B'
        assert not item['installed']
        assert item['revision']==hashlib.sha256(manifest).hexdigest()
        assert get.call_args_list[0].args[0]=='https://registry.ollama.ai/v2/library/qwen3/manifests/8b'
        assert get.call_args_list[0].kwargs['allow_redirects'] is False
        put.assert_called_once()

def test_registry_rejects_redirect_and_invalid_tag():
    with patch('lab.core.requests.get',return_value=Reply(b'',302)) as get:
        with pytest.raises(ValueError): lookup('qwen3')
        with pytest.raises(ValueError): lookup('../private')
        assert get.call_count==1

def test_registry_config_integrity():
    manifest,config=fixture()
    with patch('lab.core.requests.get',side_effect=[Reply(manifest),Reply(config+b'x')]),patch('lab.core.put') as put:
        with pytest.raises(ValueError,match='integrity'): lookup('qwen3:8b')
        put.assert_not_called()
