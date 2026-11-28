from lab.rankings import leaderboard_data
from lab.suite import CASES_V2
from lab.core import fingerprint

def fixture():
    cases=[next(c for c in CASES_V2 if c[0]==cat) for cat in ('math','coding','debugging','logic','instruction','context','tool_execution')]
    tasks=[{'endpoint':'e','model':'m','settings':{'context':4096},'case':c,'trial':0} for c in cases]
    job={'id':'j','status':'completed','mode':'quick','tasks':tasks}
    runs=[{'id':'j:'+str(i),'status':'success','verification':'verified','hardware':{'gpus':[]},'runtime':{'applied':{'context':4096},'backend':'ollama'},'category':t['case'][0],'score':1,'backend_stats':{'cache_n':0,'prompt_n':10},'model_revision_evidence':{'digest':'a'*64}} for i,t in enumerate(tasks)]
    for t,r in zip(tasks,runs):
        r.update(job=job['id'],endpoint=t['endpoint'],model=t['model'],settings=t['settings'],trial=t['trial'],prompt=t['case'][1],expected=t['case'][2],case_id=fingerprint(list(t['case'])),fingerprint=fingerprint(t))
    return job,runs

def test_qualified_builtin_suite():
    j,r=fixture()
    g=leaderboard_data([j],r)[0]
    assert g['ranking_eligible'] and g['verification']=='verified'

def test_unknown_cache_and_identity_are_observational():
    j,r=fixture()
    r[0]['backend_stats']={}
    assert not leaderboard_data([j],r)[0]['ranking_eligible']
    j,r=fixture()
    for item in r: item['model_revision_evidence']={'model_path':'mutable.gguf'}
    g=leaderboard_data([j],r)[0]
    assert not g['ranking_eligible'] and g['verification']=='observational'

def test_custom_and_incomplete_suite_are_observational():
    j,r=fixture()
    assert not leaderboard_data([{**j,'mode':'custom'}],r)[0]['ranking_eligible']
    assert not leaderboard_data([{**j,'tasks':j['tasks'][:1]}],r[:1])[0]['ranking_eligible']

def test_malformed_history_is_skipped():
    j,r=fixture()
    assert leaderboard_data([None,{},{'id':'bad','status':'completed','tasks':[{}]}],[None,{}])==[]
    r[0]['hardware']=None
    assert leaderboard_data([j],r)==[]

def test_missing_task_binding_remains_observational():
    j,r=fixture()
    del r[0]['fingerprint']
    assert not leaderboard_data([j],r)[0]['ranking_eligible']

def test_contradictory_task_binding_excludes_group():
    j,r=fixture()
    r[0]['expected']='contradictory answer'
    assert leaderboard_data([j],r)==[]
