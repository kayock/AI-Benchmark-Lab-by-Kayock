from lab import bench
from unittest.mock import patch
from lab.experiments import ollama_residency

def test_deep_json_scoring_rejected():
    text='['*2000+'0'+']'*2000
    assert bench.score(('json','test','[]'),text)[0]==0

def test_residency_invalid_digest_refused():
    ep={'id':'ollama','type':'ollama','url':'http://localhost:11434'}
    with patch('lab.core.fetch',return_value={'models':[{'name':'m','digest':'invalid'}]}),patch('lab.experiments.infer') as infer,patch('lab.core.put'):
        result=ollama_residency(ep,'m',{'context':4096},'test')
    assert result['status']=='error'
    infer.assert_not_called()
