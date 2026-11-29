import json
from unittest.mock import patch
import pytest
from lab import bench

class Reply:
    status_code=200
    def __init__(self,events,oll=False):
        self.lines=[(b'' if oll else b'data: ')+json.dumps(e).encode() for e in events]
        if not oll: self.lines.append(b'data: [DONE]')
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def raise_for_status(self): pass
    def iter_lines(self,**kwargs): yield from self.lines

@pytest.mark.parametrize('event',[
    {'model':''},{'model':False},{'choices':{}},{'choices':[{},{}]},
    {'choices':[{'index':1}]},{'choices':[{'delta':[]}]},
    {'choices':[{'delta':{'content':False}}]},
    {'choices':[{'delta':{'tool_calls':[{'function':{'arguments':{}}}]}}]},
    {'usage':[]},
])
def test_invalid_openai_events(event):
    ep={'type':'openai','url':'http://localhost/v1'}
    with patch('lab.network.requests.post',return_value=Reply([event])):
        with pytest.raises(ValueError): bench.infer(ep,'m','test',{},lambda:False)

@pytest.mark.parametrize('event',[{'done':1},{'message':[]},{'message':{'tool_calls':[{'function':{'arguments':[]}}]}}])
def test_invalid_ollama_events(event):
    ep={'type':'ollama','url':'http://localhost:11434'}
    with patch('lab.network.requests.post',return_value=Reply([event],True)):
        with pytest.raises(ValueError): bench.infer(ep,'m','test',{},lambda:False)

def test_usage_only_and_null_content_are_supported():
    ep={'type':'openai','url':'http://localhost/v1'}
    events=[{'model':'m','choices':[{'index':0,'delta':{'content':None}}]},
            {'choices':[{'delta':{'content':'4'},'finish_reason':'stop'}]},
            {'choices':[],'usage':{'completion_tokens':1}}]
    with patch('lab.network.requests.post',return_value=Reply(events)):
        assert bench.infer(ep,'m','test',{},lambda:False)['response']=='4'
