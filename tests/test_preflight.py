from unittest.mock import patch
import pytest
from fastapi.testclient import TestClient
from lab import core, preflight
from lab.app import app

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'ROOT',tmp_path)
    monkeypatch.setattr(core,'DB',tmp_path/'lab.sqlite3')
    with TestClient(app,base_url='http://127.0.0.1') as c: yield c

@pytest.mark.parametrize('backend,url,expected',[
    ('llamacpp','http://127.0.0.1:8080','http://127.0.0.1:8080/v1'),
    ('lmstudio','http://localhost:1234/','http://localhost:1234/v1'),
    ('openai','http://localhost:9000/custom/api/','http://localhost:9000/custom/api'),
    ('ollama','http://localhost:11434/','http://localhost:11434'),
])
def test_endpoint_normalization(client,backend,url,expected):
    r=client.post('/api/endpoints',json={'id':'example','type':backend,'url':url})
    assert r.status_code==200
    assert r.json()['url']==expected

@pytest.mark.parametrize('overrides',[{'url':None},{'url':'http://localhost:wrong'},{'url':'http://[broken'},{'id':5},{'id':'a/b'},{'key_env':[]},{'url':'http://user:password@localhost'}])
def test_invalid_endpoint(client,overrides):
    body={'id':'example','type':'llamacpp','url':'http://localhost:8080',**overrides}
    assert client.post('/api/endpoints',json=body).status_code==400

def test_preflight_context(client):
    with patch('lab.core.fetch',side_effect=[{'data':[{'id':'exact-model.gguf'}]},{'default_generation_settings':{'n_ctx':32768}}]) as fetch:
        result=client.get('/api/preflight/llamacpp')
        assert result.status_code==200
        assert result.json()['models']==[{'id':'exact-model.gguf','context':32768,'state':'listed'}]
        assert fetch.call_args.args[1]=='/props'
    assert client.get('/api/preflight/missing').status_code==404
    assert not core.rows('run') and not core.rows('job')

def test_router_does_not_probe_unloaded_models():
    ep={'id':'llamacpp','type':'openai','url':'http://localhost:8080/v1'}
    with patch('lab.core.fetch',return_value={'data':[{'id':'a','status':{'value':'unloaded'}}]}) as fetch:
        assert preflight.inspect(ep)['models'][0]['context'] is None
        assert fetch.call_count==1

def test_lmstudio_loaded_instance():
    ep={'id':'lmstudio','type':'openai','url':'http://localhost:1234/v1'}
    with patch('lab.core.fetch',return_value={'models':[{'type':'llm','key':'a','loaded_instances':[{'id':'a:1','config':{'context_length':65536}}]}]}):
        assert preflight.inspect(ep)['models']==[{'id':'a:1','model_key':'a','context':65536,'state':'loaded'}]

def test_ollama_resident_context():
    ep={'id':'ollama','type':'ollama','url':'http://localhost:11434'}
    with patch('lab.core.fetch',side_effect=[{'models':[{'model':'a:q4'},{'name':'b:q8'}]},{'models':[{'name':'a:q4','context_length':8192}]}]):
        assert preflight.inspect(ep)['models']==[{'id':'a:q4','context':8192,'state':'loaded'},{'id':'b:q8','context':None,'state':'not loaded'}]

def test_older_ollama_without_ps():
    ep={'id':'ollama','type':'ollama','url':'http://localhost:11434'}
    response=core.requests.Response()
    response.status_code=404
    error=core.requests.HTTPError(response=response)
    with patch('lab.core.fetch',side_effect=[{'models':[{'name':'exact:latest'}]},error]) as fetch:
        result=preflight.inspect(ep)
    assert result['models']==[{'id':'exact:latest','context':None,'state':'unknown'}]
    assert 'unavailable' in result['note']
    assert fetch.call_count==2
