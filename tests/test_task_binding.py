from lab import rankings,adapters
from lab.core import fingerprint
import pytest

def fixture():
    job={'id':'j'}
    task={'endpoint':'e','model':'m','settings':{'context':4096},'case':['math','1+1','2'],'trial':0}
    run={'id':'j:0','job':'j','endpoint':'e','model':'m','settings':task['settings'],'category':'math','prompt':'1+1','expected':'2','trial':0,'case_id':fingerprint(task['case']),'fingerprint':fingerprint(task)}
    return job,task,run

def test_complete_task_binding():
    j,t,r=fixture()
    assert rankings.task_binding(j,0,t,r)=='verified'
    del r['fingerprint']
    assert rankings.task_binding(j,0,t,r)=='legacy-missing'

@pytest.mark.parametrize('key,value',[('model','other'),('trial',False),('expected','3'),('fingerprint','invalid'),('settings',{}),('case_id','wrong'),('endpoint','other')])
def test_contradictory_task_binding(key,value):
    j,t,r=fixture()
    r[key]=value
    assert rankings.task_binding(j,0,t,r)=='mismatch'

@pytest.mark.parametrize('value',[None,'','fake',True,'a'*63])
def test_ollama_digest_rejects_invalid(value):
    assert not adapters.valid_ollama_digest(value)

def test_ollama_digest_valid():
    assert adapters.valid_ollama_digest('sha256:'+'a'*64)
    assert adapters.valid_ollama_digest('a'*64)
