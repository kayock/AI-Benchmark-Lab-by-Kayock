import struct
from unittest.mock import Mock,patch
import pytest
from lab import managed,experiments,gguf

def test_cleanup_generation_mismatch(monkeypatch):
    child=Mock()
    monkeypatch.setattr(managed,'CHILD',child)
    monkeypatch.setattr(managed,'STATE',{'generation':'new'})
    with pytest.raises(ValueError,match='generation changed'):
        managed.stop(expected_generation='old')
    child.terminate.assert_not_called()
    child.kill.assert_not_called()

def test_failed_start_does_not_stop_another_generation():
    with patch('lab.managed.status',return_value={'running':False}),patch('lab.managed.start',side_effect=ValueError('failed')),patch('lab.managed.stop') as stop,patch('lab.core.put'):
        result=experiments.cold_warm({}, {'context':4096},0,18081,'test')
    assert result['status']=='error'
    stop.assert_not_called()

def test_invalid_gguf_utf8():
    blob=b'GGUF'+struct.pack('<IQQQ',3,1,1,1)+bytes([255])+struct.pack('<II',4,1)
    with pytest.raises(ValueError): gguf.parse_prefix(blob)

def test_ollama_residency_float_context_not_verified():
    ep={'id':'ollama','type':'ollama','url':'http://localhost:11434'}
    tag={'name':'m','digest':'a'*64}
    resident={**tag,'context_length':4096.0}
    responses=[{'models':[tag]},{'models':[]},{'models':[]},{'models':[resident]},{'models':[tag]}]
    with patch('lab.core.fetch',side_effect=responses),patch('lab.experiments.infer',return_value={'reported_model':'m','finish_reason':'stop','completion_tokens':1}),patch('lab.core.put'):
        result=experiments.ollama_residency(ep,'m',{'context':4096},'test')
    assert result['status']=='incomplete'
    assert result['measurements'][0]['verified'] is False
