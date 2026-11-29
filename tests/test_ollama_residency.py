
from unittest.mock import patch
from lab.experiments import ollama_residency

EP={'id':'ollama','type':'ollama','url':'http://127.0.0.1:11434'}
MODEL='fixture:latest'
ENTRY={'name':MODEL,'digest':'a'*64,'context_length':4096}
SETTINGS={'context':4096,'max_tokens':32}
MEASURED={'reported_model':MODEL,'finish_reason':'stop','completion_tokens':4}

def run(states,allow=False,cancel=lambda:False):
    with patch('lab.core.fetch',side_effect=states) as fetch,patch('lab.adapters.post',return_value={'done':True}) as post,patch('lab.experiments.infer',return_value=MEASURED) as infer,patch('lab.core.put') as put:
        result=ollama_residency(EP,MODEL,SETTINGS,'test',allow,cancel)
        return result,post,infer,put

def inventory(*items): return {'models':list(items)}

def test_cold_then_warm():
    tag=inventory(ENTRY); empty=inventory()
    r,post,infer,put=run([tag,empty,empty,tag,tag,tag,tag,tag])
    assert r['status']=='completed' and len(r['measurements'])==2
    assert all(m['verified'] for m in r['measurements'])
    assert infer.call_count==2 and infer.call_args.args[3]['_keep_alive']=='5m'
    post.assert_not_called(); put.assert_called_once()

def test_resident_requires_permission():
    r,post,infer,_=run([inventory(ENTRY),inventory(ENTRY)])
    assert r['status']=='error' and 'confirmation' in r['error']
    post.assert_not_called(); infer.assert_not_called()

def test_explicit_unload_only_selected():
    tag=inventory(ENTRY); empty=inventory()
    r,post,infer,_=run([tag,tag,empty,empty,tag,tag,tag,tag,tag],True)
    assert r['status']=='completed'
    assert post.call_args.args[2]=={'model':MODEL,'prompt':'','stream':False,'keep_alive':0}

def test_digest_mismatch_refuses_unload():
    r,post,infer,_=run([inventory(ENTRY),inventory({**ENTRY,'digest':'changed'})],True)
    assert r['status']=='error' and 'digest mismatch' in r['error']
    post.assert_not_called(); infer.assert_not_called()

def test_alias_refuses_unload():
    r,post,infer,_=run([inventory(ENTRY),inventory(ENTRY,{**ENTRY,'name':'alias:latest'})],True)
    assert r['status']=='error' and 'another tag' in r['error']
    post.assert_not_called(); infer.assert_not_called()

def test_cancel_before_network():
    r,post,infer,put=run([],True,lambda:True)
    assert r['status']=='cancelled'
    post.assert_not_called(); infer.assert_not_called(); put.assert_called_once()
