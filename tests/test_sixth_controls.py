import pytest
from unittest.mock import patch
from fastapi import HTTPException
from lab import adapters
from lab.app import validate_settings

@pytest.mark.parametrize('settings',[{'kv_precision':[]},{'kv_precision':'bad'},{'kv_placement':'other'},{'gpu_offload':1},{'tensor_split':[True]},{'tensor_split':[0,0]},{'tensor_split':[-1,2]},{'tensor_split':[float('inf')]}])
def test_invalid_controls(settings):
    with pytest.raises(HTTPException) as exc: validate_settings(settings)
    assert exc.value.status_code==400

def test_valid_control_values_do_not_change_defaults():
    assert validate_settings({'kv_precision':'q8_0','kv_placement':'cpu','gpu_offload':False,'tensor_split':[1,0]})['context']==4096
    assert validate_settings({'timeout':1800})['timeout']==1800

def test_telemetry_drops_boolean_and_nonfinite_unknown_metrics():
    out={}
    adapters.telemetry({'timings':{'flag':True,'other':float('inf'),'count':2},'stats':{'rate':1.5}},out)
    assert out=={'count':2,'rate':1.5}

def test_llamacpp_rejects_boolean_context():
    ep={'id':'llamacpp','type':'openai','url':'http://localhost:8080/v1'}
    with patch('lab.adapters.fetch',side_effect=[{'data':[{'id':'m'}]},{'default_generation_settings':{'n_ctx':True}}]):
        with pytest.raises(ValueError): adapters.prepare(ep,'m',{'context':1})

def test_ollama_rejects_float_context_readback():
    ep={'id':'ollama','type':'ollama','url':'http://localhost:11434'}
    with patch('lab.adapters.fetch',return_value={'models':[{'name':'m','context_length':4096.0,'digest':'a'*64}]}):
        assert not adapters.prepare(ep,'m',{'context':4096})['verified']
