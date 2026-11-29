"""All simulated backends in this module are test fixtures using isolated DBs."""
import os, tempfile, threading, time, json, struct, re
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import pytest
import requests
os.environ.setdefault('LAB_DATA',tempfile.mkdtemp(prefix='lab-v2-collection-'))
from fastapi.testclient import TestClient
from lab import core, bench, adapters
from lab.app import app
from lab.suite import SUITE, CASES_V2
from lab.upgrade import kv_bytes, estimate, ranked_recommendations, group_shards, hardware_key
from lab.rankings import leaderboard_data, csv_runs
from lab.gguf import parse_prefix, architecture
from lab.process_lock import data_lock

@pytest.fixture(autouse=True)
def isolated_db(monkeypatch,tmp_path):
    monkeypatch.setattr(core,'ROOT',tmp_path); monkeypatch.setattr(core,'DB',tmp_path/'lab.sqlite3'); core.init()

CONF={'model_type':'llama','num_hidden_layers':32,'num_attention_heads':32,'num_key_value_heads':8,'hidden_size':4096,'max_position_embeddings':32768}
H={'cpu':'fixture CPU','architecture':'x86_64','threads':8,'ram_total':32*2**30,'ram_free':16*2**30,'gpus':[{'id':'g0','total_mib':6144,'free_mib':6144},{'id':'g1','total_mib':6144,'free_mib':6144}]}

def test_kv_gqa_mha_precision_and_context():
    m={'architecture_config':CONF}
    assert kv_bytes(m,4096)==512*2**20
    assert kv_bytes(m,8192)==2*kv_bytes(m,4096)
    assert kv_bytes(m,4096,'q8_0')==272*2**20
    assert kv_bytes({'architecture_config':{**CONF,'num_key_value_heads':32}},4096)==2*2**30
    assert kv_bytes({'architecture_config':{**CONF,'model_type':'deepseek_v3'}},4096) is None
    assert kv_bytes({},4096) is None

def test_kv_placement_and_individual_limits():
    model={'size':8*2**30,'architecture_config':CONF}
    r=estimate(model,H,4096); assert r['classification']=='Multi-GPU compatible'; assert len(r['evidence']['per_gpu_estimated_allocation'])==2
    assert all(n<=cap-512*2**20 for n,cap in zip(r['evidence']['per_gpu_estimated_allocation'],r['evidence']['per_gpu_free_bytes']))
    small={'size':4*2**30,'architecture_config':CONF}
    assert estimate(small,H,16384,placement='gpu')['classification']=='Multi-GPU compatible'
    assert estimate(small,H,16384,placement='cpu')['classification']=='Full GPU compatible'
    assert estimate(small,H,65536)['classification']=='Insufficient resources'
    assert estimate({'size':1},H)['classification']=='Compatibility unknown'

def test_recommendation_evidence():
    a={'name':'a','endpoint':'e','size':2*2**30,'architecture_config':CONF,'tags':['code']}; b={**a,'name':'b','tags':['tool-calling']}; c={**a,'name':'c','size':100*2**30}
    assert ranked_recommendations([a,b,c],H,[],'coding',4096,'f16','gpu',None)[0]['model']['name']=='a'
    assert ranked_recommendations([a,b,c],H,[],'tools',4096,'f16','gpu',None)[0]['model']['name']=='b'
    run={'verification':'verified','model':'b','endpoint':'e','hardware':H,'settings':{'context':4096},'category':'coding','score':1,'generation_tps':30}
    assert ranked_recommendations([a,b],H,[run],'coding',4096,'f16','gpu',None)[0]['model']['name']=='a'  # incomplete single case cannot override capability evidence
    run['verification']='simulated'; assert ranked_recommendations([a,b],H,[run],'coding',4096,'f16','gpu',None)[0]['model']['name']=='a'

def test_shards_and_pinned_sources():
    d={'sha':'abc123','siblings':[{'rfilename':'model-Q4_K_M-00002-of-00002.gguf','size':5},{'rfilename':'model-Q4_K_M-00001-of-00002.gguf','size':7,'lfs':{'sha256':'a'}},{'rfilename':'model-Q8_0-00001-of-00002.gguf','size':9},{'rfilename':'foo-BF16.gguf','size':14}]}
    a=group_shards('org/repo',d); q={m['quantization']:m for m in a}
    assert q['Q4_K_M']['size']==12 and not q['Q4_K_M']['incomplete_shards']
    assert q['Q4_K_M']['files'][0]['sha256']=='a' and '/resolve/abc123/' in q['Q4_K_M']['files'][0]['download_url']
    assert q['Q8_0']['size'] is None and q['Q8_0']['incomplete_shards']; assert q['BF16']['size']==14

def test_gguf_bounded_parser():
    def string(x): b=x.encode(); return struct.pack('<Q',len(b))+b
    pairs=[('general.architecture',8,string('llama')),('llama.block_count',4,struct.pack('<I',32)),('llama.attention.head_count',4,struct.pack('<I',32)),('llama.attention.head_count_kv',4,struct.pack('<I',8)),('llama.embedding_length',4,struct.pack('<I',4096))]
    blob=b'GGUF'+struct.pack('<IQQ',3,1,len(pairs))+b''.join(string(k)+struct.pack('<I',t)+v for k,t,v in pairs)
    info,complete=parse_prefix(blob); assert complete; assert kv_bytes({'architecture_config':architecture(info)},4096)==512*2**20
    info,complete=parse_prefix(blob[:-2]); assert not complete and info['llama.block_count']==32
    with pytest.raises(ValueError): parse_prefix(b'INVALID!')

def test_suite_size_and_keys():
    assert len(SUITE)>=150; assert len({c[1] for c in SUITE})==len(SUITE); assert {c[3] for c in SUITE}=={'easy','medium','hard'}
    assert {'math','coding','debugging','logic','instruction','context','tool_execution'}<=set(c[0] for c in SUITE)
    from lab.code_eval import TASKS
    for c in SUITE:
        answer=TASKS[c[2].removeprefix('expression:')][1] if c[0]=='coding_execution' else c[2]
        if c[0]=='coding_synthesis':
            from lab.coding import TASKS as SYNTHESIS_TASKS
            answer=SYNTHESIS_TASKS[c[2].removeprefix('function:')][1]
        assert bench.score(c[:3],answer)[0]==1
    for cat,prompt,expected,difficulty in SUITE:
        if cat=='tool_execution':
            if prompt.startswith('Select the correct tool to '):
                x,y=map(int,re.findall(r'\d+',prompt))
                assert int(expected)==(x*y if 'multiply' in prompt else y-x)
            elif prompt.startswith('Use the add tool to add '):
                a,b,c=map(int,re.findall(r'\d+',prompt)); assert int(expected)==a+b+c
            else:
                a,b=map(int,re.search(r'sum of (\d+) and (\d+)',prompt).groups()); assert int(expected)==a+b
        if cat=='math' and difficulty=='easy' and '×' in prompt:
            a,b=map(int,re.search(r'(\d+) × (\d+)',prompt).groups()); assert int(expected)==a*b
    assert bench.score(('instruction','p','[4,1]'),'[4, 1]')[0]==1

@pytest.mark.parametrize('call',[{'name':'shell','arguments':'{}'},{'name':'add','arguments':'{"a":true,"b":2}'},{'name':'add','arguments':'{"a":1,"b":2,"c":3}'}])
def test_tool_allowlist(call):
    with pytest.raises(ValueError): bench.execute_tool(call)

def test_actual_tool_execution():
    case=next(c for c in CASES_V2 if c[0]=='tool_execution'); a,b=map(int,re.search(r'sum of (\d+) and (\d+)',case[1]).groups())
    first={'response':'','finish_reason':'tool_calls','tool_calls':[{'id':'one','name':'add','arguments':json.dumps({'a':a,'b':b})}]}
    with patch('lab.bench.infer',side_effect=[first,{'response':str(a+b),'finish_reason':'stop'}]) as f:
        result=bench.tool_test({'type':'openai'},'fixture',case,{},lambda:False)
        assert result['score']==1 and result['tool_evidence']['executed']; assert f.call_args.args[3]['_tool_messages'][-1]['content']==str(a+b)

class Stream:
    status_code=200
    def __init__(self,lines): self.lines=lines
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def raise_for_status(self): pass
    def iter_lines(self,**kwargs): yield from self.lines

def sse(*events): return [b'data: '+json.dumps(d).encode() for d in events]

def test_llama_stream_telemetry():
    ep={'id':'llamacpp','type':'openai','url':'http://localhost/v1'}; events=sse({'choices':[{'delta':{'content':'4'}}]}, {'choices':[{'delta':{},'finish_reason':'stop'}],'timings':{'predicted_n':3,'predicted_per_second':12,'prompt_n':5,'prompt_per_second':99},'usage':{'completion_tokens':3,'prompt_tokens':5}})+[b'data: [DONE]']
    with patch('lab.bench.requests.post',return_value=Stream(events)) as f:
        r=bench.infer(ep,'fixture','2+2',{},lambda:False); assert r['generation_tps']==12 and r['prompt_tps']==99 and r['completion_tokens']==3; assert f.call_args.kwargs['json']['cache_prompt'] is False

def test_lmstudio_native_stream_telemetry():
    ep={'id':'lmstudio','type':'openai','url':'http://localhost/v1'}; events=sse({'type':'chat.start','model_instance_id':'m'}, {'type':'model_load.end','load_time_seconds':2}, {'type':'message.delta','content':'4'}, {'type':'chat.end','result':{'stats':{'input_tokens':5,'total_output_tokens':1,'tokens_per_second':15}}})
    with patch('lab.adapters.requests.post',return_value=Stream(events)) as f:
        r=bench.infer(ep,'m','2+2',{},lambda:False); assert r['generation_tps']==15 and r['completion_tokens']==1 and r['load_s']==2 and r['prompt_tps'] is None; assert f.call_args.args[0].endswith('/api/v1/chat') and f.call_args.kwargs['json']['store'] is False

def test_incomplete_stream_rejected():
    with patch('lab.bench.requests.post',return_value=Stream(sse({'choices':[{'delta':{'content':'x'}}]}))):
        with pytest.raises(RuntimeError,match='Incomplete'): bench.infer({'type':'openai','url':'http://localhost/v1'},'m','p',{},lambda:False)

def test_lm_load_and_verify_readback():
    ep={'id':'lmstudio','type':'openai','url':'http://localhost/v1'}; cfg={'context_length':8192,'flash_attention':True,'offload_kv_cache_to_gpu':False}; before={'models':[{'key':'m','loaded_instances':[]}]}; after={'models':[{'key':'m','loaded_instances':[{'id':'instance','config':cfg}]}]}
    with patch('lab.adapters.fetch',side_effect=[before,after,after]),patch('lab.adapters.post',return_value={'instance_id':'instance','load_time_seconds':1.5}) as post:
        e=adapters.prepare(ep,'m',{'context':8192,'flash_attention':True,'offload_kv_cache_to_gpu':False}); assert e['verified'] and e['load_s']==1.5 and e['model']=='instance'; assert post.call_args.args[2]['context_length']==8192; assert adapters.after(ep,'instance',{},e)['verified']
    with patch('lab.adapters.fetch',side_effect=[before,before,before]),patch('lab.adapters.post',return_value={'instance_id':'instance'}) as post:
        with pytest.raises(ValueError,match='ownership not verified'): adapters.prepare(ep,'m',{'context':8192})
        assert post.call_count==1
        assert post.call_args.args[1]=='/api/v1/models/load'
    wrong={'models':[{'key':'m','loaded_instances':[{'id':'instance','config':{'context_length':2048}}]}]}
    with patch('lab.adapters.fetch',side_effect=[before,wrong,wrong,before]),patch('lab.adapters.post',return_value={'instance_id':'instance'}) as post:
        with pytest.raises(ValueError,match='did not verify'): adapters.prepare(ep,'m',{'context':8192})
        assert post.call_count==2
        assert post.call_args.args[1]=='/api/v1/models/unload'
        assert post.call_args.args[2]=={'instance_id':'instance'}

def test_llama_context_readback_and_unsupported_control():
    ep={'id':'llamacpp','type':'openai','url':'http://localhost/v1'}; data={'data':[{'id':'m'}]}; props={'default_generation_settings':{'n_ctx':4096}}
    with patch('lab.adapters.fetch',side_effect=[data,props]): assert adapters.prepare(ep,'m',{'context':4096})['verified']
    with patch('lab.adapters.fetch',side_effect=[data,props]):
        with pytest.raises(ValueError): adapters.prepare(ep,'m',{'context':8192})
    with patch('lab.adapters.fetch',side_effect=[data,props]):
        with pytest.raises(ValueError): adapters.prepare(ep,'m',{'context':4096,'num_gpu':20})

def test_ollama_readback_rejects_unverified_offload():
    ep={'id':'ollama','type':'ollama','url':'http://localhost'}; s={'context':4096,'num_gpu':12}
    with patch('lab.adapters.fetch',return_value={'models':[{'name':'m','context_length':4096}]}):
        e=adapters.prepare(ep,'m',s); assert not adapters.after(ep,'m',s,e)['verified']

def test_rankings_fail_closed_and_coverage():
    case=['math','2+2','4']; task={'endpoint':'e','model':'m','settings':{'context':4096},'case':case,'trial':0}; j={'id':'j','status':'completed','tasks':[task]}; r={'id':'j:0','status':'success','verification':'verified','hardware':H,'runtime':{'applied':{'context':4096},'backend':'ollama'},'category':'math','score':1,'generation_tps':7}
    assert leaderboard_data([j],[r])[0]['accuracy']==1
    for status in ('failed','simulated','incomplete','legacy'):
        assert leaderboard_data([j],[{**r,'verification':status}])==[]
    assert leaderboard_data([{**j,'tasks':[task,task]}],[r])==[]
    assert leaderboard_data([{**j,'status':'paused'}],[r])==[]
    j2={'id':'j2','status':'completed','tasks':[{**task,'case':['math','3+3','6']}]}; r2={**r,'id':'j2:0'}
    assert len({x['cohort'] for x in leaderboard_data([j,j2],[r,r2])})==2

def test_csv_formula_protection():
    text=csv_runs([{'id':'1','response':'=HYPERLINK("bad")','prompt':'normal','verification':'failed'}]); assert "'=HYPERLINK" in text and 'verification' in text

def test_data_lock():
    with data_lock():
        with pytest.raises(RuntimeError):
            with data_lock(): pass
    with data_lock(): pass

def wait_until(fn,timeout=8):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        v=fn()
        if v: return v
        time.sleep(.03)
    raise AssertionError('Timed out')

@pytest.fixture
def fake_http(monkeypatch):
    """Real HTTP transport, fixture inference only. No data leaves localhost."""
    # Queue timing must not depend on runner-specific PowerShell/driver discovery.
    monkeypatch.setattr(bench, "hardware", lambda: {**H, "cpu_percent": 0, "gpus": []})
    monkeypatch.setattr(bench, "hardware_sample", lambda: {**H, "cpu_percent": 0, "gpus": []})
    state={'active':0,'max_active':0,'requests':0,'lock':threading.Lock(),'hold':threading.Event(),'entered':threading.Event()}; state['hold'].set()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*a): pass
        def reply(self,data):
            b=json.dumps(data).encode(); self.send_response(200); self.send_header('Content-Type','application/json'); self.send_header('Content-Length',str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self):
            if self.path=='/api/ps': self.reply({'models':[{'name':'fixture','context_length':4096,'digest':'a'*64}]})
            elif self.path=='/api/version': self.reply({'version':'0.6.0'})
            elif self.path=='/api/tags': self.reply({'models':[{'name':'fixture','digest':'a'*64,'size':1000,'details':{'family':'llama'}}]})
            else: self.send_error(404)
        def do_POST(self):
            d=json.loads(self.rfile.read(int(self.headers.get('Content-Length',0))))
            if self.path=='/api/show': self.reply({'model_info':{'general.architecture':'llama','llama.block_count':32,'llama.attention.head_count':32,'llama.attention.head_count_kv':8,'llama.embedding_length':4096},'capabilities':['tools']}); return
            if self.path!='/api/chat': self.send_error(404); return
            if d.get('model')=='failure': self.send_error(500); return
            with state['lock']:
                state['active']+=1; state['max_active']=max(state['max_active'],state['active']); state['requests']+=1
            try:
                self.send_response(200); self.send_header('Content-Type','application/x-ndjson'); self.end_headers(); state['entered'].set(); state['hold'].wait(4)
                msg={'content':'4'}
                if d.get('tools'):
                    msg={'content':'','tool_calls':[{'function':{'name':'add','arguments':{'a':13,'b':10}}}]}
                elif d['messages'][-1]['role']=='tool': msg={'content':d['messages'][-1]['content']}
                self.wfile.write((json.dumps({'model':d['model'],'message':msg,'done':False})+'\n').encode()); self.wfile.flush(); self.wfile.write((json.dumps({'model':d['model'],'done':True,'done_reason':'stop','eval_count':1,'eval_duration':100000000,'prompt_eval_count':5,'prompt_eval_duration':50000000})+'\n').encode()); self.wfile.flush()
            except (BrokenPipeError,ConnectionResetError): pass
            finally:
                with state['lock']: state['active']-=1
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler); th=threading.Thread(target=server.serve_forever,daemon=True); th.start()
    try: yield 'http://127.0.0.1:'+str(server.server_port),state
    finally: state['hold'].set(); server.shutdown(); server.server_close(); th.join(2)

def test_http_queue_concurrency_and_failure(fake_http):
    url,state=fake_http
    with TestClient(app,base_url='http://127.0.0.1') as c:
        c.post('/api/endpoints',json={'id':'f','type':'ollama','url':url}).raise_for_status(); m=c.post('/api/installed/f').json()[0]; assert m['architecture_config']['num_hidden_layers']==32
        def submit(model='fixture'):
            return c.post('/api/jobs',json={'mode':'custom','targets':[{'endpoint':'f','model':model}],'cases':[['math','2+2','4']]}).json()['id']
        with ThreadPoolExecutor(max_workers=3) as pool: ids=list(pool.map(lambda _:submit(),range(3)))
        failed=submit('failure')
        wait_until(lambda: all(core.get('job',i)['status']=='completed' for i in ids) and core.get('job',failed)['status']=='error'); assert state['max_active']==1 and state['requests']==3
        rs=core.rows('run'); assert len(rs)==4 and sum(r['verification']=='verified' for r in rs)==3; assert core.get('run',failed+':0')['verification']=='failed'; assert len(c.get('/api/leaderboard').json())==3
        assert c.get('/api/export.csv').status_code==200

def test_http_pause_resume_cancel(fake_http):
    url,state=fake_http; state['hold'].clear()
    with TestClient(app,base_url='http://127.0.0.1') as c:
        c.post('/api/endpoints',json={'id':'f','type':'ollama','url':url}).raise_for_status()
        def submit(): return c.post('/api/jobs',json={'mode':'custom','targets':[{'endpoint':'f','model':'fixture'}],'cases':[['math','2+2','4']]}).json()['id']
        jid=submit(); assert state['entered'].wait(4)
        assert c.post('/api/jobs/'+jid+'/pause').json()['status']=='paused'; assert c.post('/api/jobs/'+jid+'/resume').json()['status']=='queued'; state['hold'].set()
        wait_until(lambda:core.get('job',jid)['status']=='completed'); assert core.get('run',jid+':0')['score']==1; assert any(r['job']==jid for r in core.rows('attempt'))
        state['hold'].clear(); state['entered'].clear(); jid2=submit(); assert state['entered'].wait(4)
        assert c.post('/api/jobs/'+jid2+'/cancel').json()['status']=='cancelled'; state['hold'].set(); wait_until(lambda:any(r['job']==jid2 for r in core.rows('attempt'))); assert core.get('run',jid2+':0') is None

def test_restart_recovery_and_legacy_data():
    core.put('endpoint','old',{'id':'old','type':'ollama','url':'http://127.0.0.1:9999'}); core.put('run','old-run',{'id':'old-run','status':'success','settings':{'context':1024}}); core.put('job','old-job',{'id':'old-job','status':'running','tasks':[]}); core.put('settings','main',{'custom':True})
    with TestClient(app,base_url='http://127.0.0.1') as c:
        assert core.get('job','old-job')['status']=='paused'; assert core.get('settings','main')['custom']; assert c.get('/api/runs').json()[0]['id']=='old-run'; assert c.get('/api/leaderboard').json()==[]; assert c.get('/api/version').json()=={'version':app.version}
        assert c.post('/api/jobs',json={'targets':[{'endpoint':'old','model':'m','settings':{'_tool_messages':[]}}]}).status_code==400


def test_http_tool_queue_and_optimization(fake_http):
    url,state=fake_http
    with TestClient(app,base_url='http://127.0.0.1') as c:
        c.post('/api/endpoints',json={'id':'f','type':'ollama','url':url}).raise_for_status()
        case=next(x for x in CASES_V2 if x[0]=='tool_execution')
        jid=c.post('/api/jobs',json={'mode':'custom','targets':[{'endpoint':'f','model':'fixture'}],'cases':[case]}).json()['id']
        wait_until(lambda:core.get('job',jid)['status']=='completed'); r=core.get('run',jid+':0'); assert r['score']==1 and r['tool_evidence']['executed'] and r['tool_evidence']['result']=='23'; assert state['requests']==2
        assert c.post('/api/optimization',json={'endpoint':'f','model':'fixture','matrix':{'num_gpu':[0,2]}}).status_code==400
        # A single approved context sweep can be scheduled and must persist its flag.
        state['hold'].clear(); job=c.post('/api/optimization',json={'endpoint':'f','model':'fixture','matrix':{'context':[4096]},'mode':'quick'}).json(); assert job['optimization'] and len(job['tasks'])==7
        assert c.post('/api/jobs/'+job['id']+'/cancel').status_code==200; state['hold'].set()

def test_ollama_preflight_load_readback():
    ep={'type':'ollama','url':'http://localhost'}; loaded={'models':[{'name':'m','context_length':8192,'digest':'a'*64}]}
    with patch('lab.adapters.fetch',side_effect=[{'models':[]},loaded,loaded]),patch('lab.adapters.post',return_value={'load_duration':2000000000}) as f:
        e=adapters.prepare(ep,'m',{'context':8192,'require_verified':True}); assert e['verified'] and e['load_s']==2; assert f.call_args.args[1]=='/api/generate'; assert adapters.after(ep,'m',{'context':8192},e)['verified']
    with patch('lab.adapters.fetch',return_value={'models':[{'name':'m','context_length':4096}]}),patch('lab.adapters.post',return_value={}):
        with pytest.raises(ValueError,match='did not verify'): adapters.prepare(ep,'m',{'context':8192,'require_verified':True})


def test_discovery_metadata_http_fixture():
    import io,json,requests
    from lab.upgrade import discover_v2
    def response(data):
        r=requests.Response()
        r.status_code=200
        r.raw=io.BytesIO(json.dumps(data).encode('utf-8'))
        return r
    revision='a'*40
    details={'sha':revision,'siblings':[{'rfilename':'model-Q4_K_M.gguf','size':2345},{'rfilename':'config.json','size':12}], 'cardData':{'license':'mit'},'tags':['code']}
    with patch('lab.core.requests.get',side_effect=[response([{'id':'org/model'}]),response(details),response(CONF)]) as get:
        found=discover_v2('model')
        assert len(found)==1 and found[0]['architecture_config']==CONF and found[0]['license']=='mit'
        assert core.get('model',found[0]['id'])==found[0]
        assert found[0]['revision']==revision
        assert all(call.kwargs['stream'] is True and call.kwargs['allow_redirects'] is False for call in get.call_args_list)
        assert get.call_args_list[2].args[0].endswith('/resolve/'+revision+'/config.json')


def test_llama_router_load_readback():
    ep={'id':'llamacpp','type':'openai','url':'http://localhost/v1'}; before={'data':[{'id':'m','status':{'value':'unloaded'}}]}; after={'data':[{'id':'m','status':{'value':'loaded'}}]}; props={'default_generation_settings':{'n_ctx':4096},'model_path':'m.gguf','build_info':'fixture'}
    with patch('lab.adapters.fetch',side_effect=[before,after,props,props]),patch('lab.adapters.post',return_value={'success':True}) as post:
        evidence=adapters.prepare(ep,'m',{'context':4096}); assert evidence['verified'] and evidence['load_request_s']>=0; assert post.call_args.args[1]=='/models/load'; assert adapters.after(ep,'m',{},evidence)['verified']


def test_speed_requires_complete_metric_coverage():
    t={'endpoint':'e','model':'m','settings':{},'case':['math','2+2','4'],'trial':0}; j={'id':'j','status':'completed','tasks':[t,{**t,'trial':1}]}; r={'status':'success','verification':'verified','hardware':H,'runtime':{'applied':{},'backend':'ollama'},'category':'math','score':1,'generation_tps':7}
    output=leaderboard_data([j],[{**r,'id':'j:0'},{**r,'id':'j:1','generation_tps':None}])[0]; assert output['accuracy']==1 and output['generation_tps'] is None and output['speed_samples']==1

@pytest.mark.parametrize('expected,answer',[('{"count":1}','{"count":true}'),('[1]','[true]'),('{"a":1}','{"a":0,"a":1}'),('{"a":1}','{"a":NaN}')])
def test_strict_json_regression(expected,answer):
    assert bench.score(('json','p',expected),answer)[0]==0

def test_credentials_and_inventory(monkeypatch):
    monkeypatch.setenv('UNRELATED_SECRET','not-for-lab')
    with pytest.raises(ValueError): core.headers({'key_env':'UNRELATED_SECRET'})
    monkeypatch.setenv('LAB_API_KEY_TEST','explicit')
    assert core.headers({'key_env':'LAB_API_KEY_TEST'})=={'Authorization':'Bearer explicit'}
    core.put('model','e:old',{'id':'e:old','endpoint':'e','installed':True})
    core.reconcile_inventory({'id':'e'},[])
    assert core.get('model','e:old')['installed'] is False

def test_tool_interaction_aggregation():
    a={'completion_tokens':10,'prompt_tokens':20,'generation_tps':5,'prompt_processed_tokens':20,'prompt_tps':10,'ttft_s':0.2}
    b={'completion_tokens':30,'prompt_tokens':50,'generation_tps':15,'prompt_processed_tokens':50,'prompt_tps':25,'ttft_s':0.3}
    r=bench.aggregate_tool_turns([a,b],5)
    assert r['completion_tokens']==40 and r['prompt_tokens']==70
    assert r['generation_tps']==10 and r['total_s']==5
    assert r['interaction_turns']==2 and r['ttft_s']==0.2
    assert bench.aggregate_tool_turns([a,{**b,'generation_tps':None}],5)['generation_tps'] is None

def test_mixed_measurement_revisions_excluded():
    t={'endpoint':'e','model':'m','settings':{},'case':['math','2+2','4'],'trial':0}
    j={'id':'j','status':'completed','tasks':[t,{**t,'trial':1}]}
    r={'status':'success','verification':'verified','hardware':H,'runtime':{'applied':{},'backend':'ollama'},'category':'math','score':1,'generation_tps':7}
    assert leaderboard_data([j],[{**r,'id':'j:0','version':'0.2.1'},{**r,'id':'j:1','version':'0.2.2'}])==[]
    result=leaderboard_data([j],[{**r,'id':'j:0','version':'0.2.2'},{**r,'id':'j:1','version':'0.2.2','score':0}])[0]
    assert result['unique_scored_cases']==1 and result['repeated_cases']==1
    assert result['case_macro_accuracy']==0.5 and result['mean_repeat_score_range']==1


def test_dependent_tool_execution():
    case=next(c for c in CASES_V2 if c[1].startswith('Use the add tool to add '))
    a,b,c=map(int,re.findall(r'\d+',case[1]))
    def turn(x,y,i):
        return {'response':'','finish_reason':'tool_calls','tool_calls':[{'id':str(i),'name':'add','arguments':json.dumps({'a':x,'b':y})}]}
    final={'response':str(a+b+c),'finish_reason':'stop','tool_calls':[]}
    with patch('lab.bench.infer',side_effect=[turn(a,b,1),turn(a+b,c,2),final]) as f:
        result=bench.tool_test({'type':'openai'},'fixture',case,{},lambda:False)
        assert result['score']==1 and result['interaction_turns']==3
        assert len(result['tool_evidence']['steps'])==2
        assert f.call_args.args[3]['_tool_messages'][-1]['content']==str(a+b+c)
    with patch('lab.bench.infer',side_effect=[turn(a,b,1),turn(a,b,2)]) as f:
        assert bench.tool_test({'type':'openai'},'fixture',case,{},lambda:False)['score']==0
        assert f.call_count==2
    with patch('lab.bench.infer',return_value=final):
        assert bench.tool_test({'type':'openai'},'fixture',case,{},lambda:False)['score']==0


@pytest.mark.parametrize('operation', ['multiply','subtract'])
@pytest.mark.parametrize('retry', [False,True])
def test_tool_selection_and_recovery(operation,retry):
    case=next(c for c in CASES_V2 if c[1].startswith('Select the correct tool to '+operation) and ('Retry once' in c[1])==retry)
    x,y=map(int,re.findall(r'\d+',case[1]))
    a,b=(x,y) if operation=='multiply' else (y,x)
    def turn(i):
        return {'response':'','finish_reason':'tool_calls','tool_calls':[{'id':str(i),'name':operation,'arguments':json.dumps({'a':a,'b':b})}]}
    final={'response':case[2],'finish_reason':'stop','tool_calls':[]}
    turns=[turn(1)]+([turn(2)] if retry else [])+[final]
    with patch('lab.bench.infer',side_effect=turns) as f:
        result=bench.tool_test({'type':'openai'},'fixture',case,{},lambda:False)
        assert result['score']==1 and result['interaction_turns']==len(turns)
        steps=result['tool_evidence']['steps']
        assert steps[-1]['status']=='success'
        if retry:
            assert steps[0]['status']=='injected_transient_error'
            assert steps[0]['result'].startswith('ERROR:')
        assert f.call_args.args[3]['_tool_messages'][-1]['content']==case[2]
    bad=turn(1); bad['tool_calls'][0]['name']='add'
    with patch('lab.bench.infer',return_value=bad):
        assert bench.tool_test({'type':'openai'},'fixture',case,{},lambda:False)['score']==0
    if retry:
        with patch('lab.bench.infer',side_effect=[turn(1),final]):
            assert bench.tool_test({'type':'openai'},'fixture',case,{},lambda:False)['score']==0
