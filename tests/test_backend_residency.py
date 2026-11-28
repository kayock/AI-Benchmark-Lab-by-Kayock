
from unittest.mock import patch
from lab.experiments import backend_residency

SETTINGS={'context':4096,'max_tokens':32}
LM={'id':'lmstudio','type':'openai','url':'http://127.0.0.1:1234/v1'}
ROUTER={'id':'llamacpp','type':'openai','url':'http://127.0.0.1:8080/v1'}
EMPTY={'key':'fixture','type':'llm','loaded_instances':[],'size_bytes':123}
LOADED={**EMPTY,'loaded_instances':[{'id':'new','config':{'context_length':4096}}]}
def lm(m): return {'models':[m]}
def router(state): return {'data':[{'id':'fixture','status':{'value':state}}]}
PROPS={'model_path':'fixture.gguf','default_generation_settings':{'n_ctx':4096}}
def run(ep,states,reply,exact,cancel=lambda:False):
    with patch('lab.core.fetch',side_effect=states),patch('lab.adapters.post',return_value=reply) as post,patch('lab.adapters.unload_owned_lm_instance') as unload,patch('lab.experiments.infer',return_value={'reported_model':exact,'finish_reason':'stop','completion_tokens':4}) as infer,patch('lab.core.put') as put:
        result=backend_residency(ep,'fixture',SETTINGS,'test',cancel)
        return result,post,unload,infer,put

def test_lm_load_and_owned_cleanup():
    r,p,u,i,_=run(LM,[lm(EMPTY)]+[lm(LOADED)]*6,{'instance_id':'new','load_time_seconds':1},'new')
    assert r['status']=='completed' and len(r['measurements'])==2
    assert r['load']['backend_load_s']==1
    assert i.call_count==2 and u.call_args.args[1]=='new' and u.call_args.args[3]=='fixture'

def test_lm_preserves_existing():
    r,p,u,i,_=run(LM,[lm(LOADED)],{},'new')
    assert r['status']=='error'
    p.assert_not_called(); u.assert_not_called(); i.assert_not_called()

def test_router_load_and_repeat():
    states=[router('unloaded'),router('loaded')]+[x for _ in range(5) for x in (router('loaded'),PROPS)]
    r,p,u,i,_=run(ROUTER,states,{'success':True},'fixture')
    assert r['status']=='completed' and i.call_count==2
    assert p.call_args.args[1]=='/models/load'
    u.assert_not_called()

def test_router_preserves_existing():
    r,p,u,i,_=run(ROUTER,[router('loaded')],{},'fixture')
    assert r['status']=='error'
    p.assert_not_called(); u.assert_not_called(); i.assert_not_called()

def test_lm_context_mismatch_cleanup():
    wrong={**LOADED,'loaded_instances':[{'id':'new','config':{'context_length':2048}}]}
    r,p,u,i,_=run(LM,[lm(EMPTY),lm(wrong),lm(wrong)],{'instance_id':'new'},'new')
    assert r['status']=='error'
    i.assert_not_called(); assert u.call_args.args[1]=='new'

def test_cancel_before_network():
    r,p,u,i,put=run(LM,[],{},'new',lambda:True)
    assert r['status']=='cancelled'
    p.assert_not_called(); u.assert_not_called(); i.assert_not_called(); put.assert_called_once()
