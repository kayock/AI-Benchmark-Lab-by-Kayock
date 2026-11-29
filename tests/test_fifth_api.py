from fastapi.testclient import TestClient
from lab.app import app
from unittest.mock import patch

def test_wrong_origin_scheme():
    with TestClient(app,base_url='http://127.0.0.1') as c:
        assert c.post('/api/jobs',headers={'origin':'https://127.0.0.1'},json={}).status_code==403

def test_invalid_ids_and_cases():
    with TestClient(app,base_url='http://127.0.0.1') as c:
        assert c.post('/api/model-metadata',json={'id':[]}).status_code==400
        assert c.post('/api/optimization',json={'endpoint':[]}).status_code==400
        assert c.post('/api/jobs',json={'targets':[{}],'mode':'custom','cases':1}).status_code==400

def test_backend_transport_mismatch():
    with TestClient(app,base_url='http://127.0.0.1') as c:
        assert c.post('/api/endpoints',json={'id':'bad','type':'openai','backend':'ollama','url':'http://localhost:11434'}).status_code==400

def test_queue_aggregate_case_limit():
    with TestClient(app,base_url='http://127.0.0.1') as c:
        body={'targets':[{'endpoint':'ollama','model':'m'}]*2,'mode':'custom','trials':20,'cases':[['math','x'*900000,'1']]}
        assert c.post('/api/jobs',json=body).status_code==400
