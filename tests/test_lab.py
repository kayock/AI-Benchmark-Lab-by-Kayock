import os, tempfile
os.environ['LAB_DATA']=tempfile.mkdtemp(prefix='lab-test-')
from lab.core import *
from lab.bench import score,infer,summarize
from lab.app import app
from fastapi.testclient import TestClient
from unittest.mock import patch

def test_database():
    init(); put('test','one',{'a':1}); assert get('test','one')=={'a':1}
def test_hardware():
    h=hardware(); assert h['ram_total']>0 and h['threads']>0

def test_independent_gpu():
    h={'gpus':[{'free_mib':6144},{'free_mib':6144}],'ram_free':16*2**30}
    assert recommend({'size':8*2**30},h)['classification']=='Multi-GPU compatible'
    assert recommend({'size':None},h)['classification']=='Compatibility unknown'
    assert recommend({'size':100*2**30},h)['classification']=='Insufficient resources'
def test_scoring():
    assert score(('json','p','{"x":1}'),' {"x": 1} ')[0]==1
    assert score(('creative','p',None),'story')[0] is None
    assert score(('math','p','4'),'5')[0]==0

def test_stream_fixture():
    class Response:
        status_code=200
        def __enter__(self): return self
        def __exit__(self,*a): pass
        def raise_for_status(self): pass
        def iter_lines(self,**kw):
            yield b'{"message":{"content":"4"},"done":false}'
            yield b'{"done":true,"eval_count":2,"eval_duration":1000000000,"prompt_eval_count":5,"prompt_eval_duration":500000000}'
    with patch('lab.bench.requests.post',return_value=Response()):
        r=infer({'type':'ollama','url':'http://localhost'},'fixture','2+2',{},lambda:False)
        assert r['response']=='4' and r['generation_tps']==2 and r['prompt_tps']==10

def test_api():
    with TestClient(app,base_url='http://127.0.0.1') as c:
        assert c.get('/').status_code==200
        assert c.get('/api/hardware').json()['ram_total']>0
        assert c.get('/api/leaderboard').json()==[]
        assert c.post('/api/jobs',json={}).status_code==400
        assert c.post('/api/ollama/ollama/delete',json={'model':'test'}).status_code==400
        assert c.post('/api/endpoints',headers={'origin':'http://evil.example'},json={}).status_code==403
