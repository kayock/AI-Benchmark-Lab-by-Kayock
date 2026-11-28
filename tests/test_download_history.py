from unittest.mock import patch
from fastapi.testclient import TestClient
from lab import core
from lab.app import app, recover_downloads
from lab.launcher import stop_request
import pytest

def setup_db(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'ROOT',tmp_path)
    monkeypatch.setattr(core,'DB',tmp_path/'lab.sqlite3')
    core.init()

def test_download_recovery(tmp_path,monkeypatch):
    setup_db(tmp_path,monkeypatch)
    core.put('download','old',{'transfer_id':'old','status':'running'})
    recover_downloads()
    assert core.get('download','old')['status']=='interrupted'

def test_download_history_persisted(tmp_path,monkeypatch):
    setup_db(tmp_path,monkeypatch)
    import importlib
    module=importlib.import_module('lab.app')
    with TestClient(app,base_url='http://127.0.0.1') as c:
        core.put('model','m',{'id':'m','source':'huggingface'})
        with patch('lab.downloads.download_model',return_value={'verified':True}):
            response=c.post('/api/downloads/start',json={'id':'m','confirm':True})
            assert response.status_code==200
            module.DOWNLOAD_THREAD.join(timeout=5)
        history=c.get('/api/downloads/history').json()
        assert history['total']==1 and history['items'][0]['status']=='completed'
        assert history['items'][0]['transfer_id']==response.json()['transfer_id']
        assert c.get('/api/downloads/history?limit=201').status_code==400
    with TestClient(app,base_url='http://127.0.0.1') as c:
        assert c.get('/api/downloads/history').json()['total']==1

def test_stop_request_is_generation_scoped(tmp_path,monkeypatch):
    setup_db(tmp_path,monkeypatch)
    with pytest.raises(RuntimeError): stop_request()
    import os
    core.put('launcher','active',{'generation':'old','status':'running','pid':os.getpid(),'create_time':core.psutil.Process(os.getpid()).create_time()})
    assert stop_request()=='old'
    core.put('launcher','active',{'generation':'new','status':'running'})
    assert core.get('launcher-stop','new') is None
    assert core.get('launcher-stop','old')['generation']=='old'
