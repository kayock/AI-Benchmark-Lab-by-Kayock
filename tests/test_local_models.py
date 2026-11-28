import struct
from unittest.mock import patch
import pytest
from lab import core
from lab.local_models import scan_local
from lab.upgrade import layer_split_plan
from lab.adapters import unload_owned_lm_instance

def gguf():
    def string(s):
        b=s.encode()
        return struct.pack('<Q',len(b))+b
    return b'GGUF'+struct.pack('<IQQ',3,0,1)+string('general.architecture')+struct.pack('<I',8)+string('llama')

def test_local_discovery(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'ROOT',tmp_path)
    monkeypatch.setattr(core,'DB',tmp_path/'test.sqlite')
    core.init()
    (tmp_path/'model-Q4_K_M.gguf').write_bytes(gguf())
    (tmp_path/'other-Q8_0-00001-of-00002.gguf').write_bytes(gguf())
    found=scan_local(str(tmp_path))
    models={m['name']:m for m in found['models']}
    m=models['model-Q4_K_M.gguf']
    assert m['architecture']=='llama' and m['quantization']=='Q4_K_M'
    assert m['local_present'] and not m['installed']
    assert core.get('model',m['id'])==m
    assert models['other-Q8_0.gguf']['incomplete_shards']
    assert models['other-Q8_0.gguf']['size'] is None

def test_layer_split():
    assert layer_split_plan(100,0,10,[55,55])==[50,50]
    assert layer_split_plan(100,0,10,[49,51]) is None
    assert layer_split_plan(100,20,10,[60,60])==[60,60]
    assert layer_split_plan(100,0,None,[100]) is None

def test_unload_ownership():
    ep={'url':'http://localhost:1234/v1','type':'openai'}
    with patch('lab.adapters.post') as post, patch('lab.adapters.fetch',return_value={'models':[]}):
        owned={'lab-created'}
        with pytest.raises(ValueError):
            unload_owned_lm_instance(ep,'external',owned)
        post.assert_not_called()
        unload_owned_lm_instance(ep,'lab-created',owned)
        assert not owned
        assert post.call_args.args[2]=={'instance_id':'lab-created'}
