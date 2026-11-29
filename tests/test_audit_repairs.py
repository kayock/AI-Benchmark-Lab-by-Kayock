from lab.upgrade import hardware_key, TASK_CATEGORIES
from lab.downloads import digest
import pytest

def test_gpu_order_independent():
    a={'id':'a','total_mib':4}; b={'id':'b','total_mib':8}
    assert hardware_key({'gpus':[a,b]})==hardware_key({'gpus':[b,a]})

def test_executable_coding_evidence():
    assert 'coding_execution' in TASK_CATEGORIES['coding']

def test_checksum_cancellation(tmp_path):
    p=tmp_path/'weights.gguf'; p.write_bytes(b'fixture')
    with pytest.raises(InterruptedError): digest(p,lambda:True)
    assert p.read_bytes()==b'fixture'

from lab.upgrade import hybrid_layer_plan

def test_hybrid_rejects_fractional_gpu_pool():
    assert hybrid_layer_plan(100,0,10,[9,9],90,0,'cpu') is None

def test_hybrid_cpu_kv_and_whole_layers():
    result=hybrid_layer_plan(100,20,10,[35,25],75,5,'cpu')
    assert result=={'gpu':[30,20],'cpu_bytes':75,'cpu_layers':5}

def test_hybrid_gpu_kv_reserved_on_single_device():
    assert hybrid_layer_plan(100,30,10,[20,20],100,0,'gpu') is None
    result=hybrid_layer_plan(100,30,10,[55,25],85,5,'gpu')
    assert result=={'gpu':[50,0],'cpu_bytes':85,'cpu_layers':8}

from lab.bench import tool_turn_complete

def test_truncated_tool_turn():
    assert not tool_turn_complete({'finish_reason':'length'}, {})
    assert not tool_turn_complete({'completion_tokens':256}, {})
    assert tool_turn_complete({'completion_tokens':255}, {})
    assert tool_turn_complete({}, {})

from lab import core
from lab.downloads import reset_partials

def test_reset_retains_verified_weights(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'ROOT',tmp_path)
    model={'id':'hf:fixture','source':'huggingface','revision':'a'*40,'files':[{'name':'model.gguf'}]}
    root=tmp_path/'downloads'/core.fingerprint([model['id'],model['revision']])
    root.mkdir(parents=True)
    final=root/'model.gguf'; final.write_bytes(b'verified')
    partial=root/'model.gguf.part'; partial.write_bytes(b'bad')
    assert reset_partials(model)=={'removed':['model.gguf.part']}
    assert final.read_bytes()==b'verified' and not partial.exists()
    assert reset_partials(model)=={'removed':[]}

from lab.rankings import efficiency_metrics
from lab.version import VERSION
from lab.app import app
from fastapi.testclient import TestClient

def test_efficiency_requires_complete_evidence():
    record={'score':1,'telemetry':{'scope':'whole local system, not remote backend or isolated model process','peak_system_ram_used':2**30,'per_gpu':{'a':{'peak_used_mib':100},'b':{'peak_used_mib':200}}},'model_identity':{'digest':'fixture','parameters':2*10**9},'model_revision_evidence':{'digest':'fixture'}}
    m=efficiency_metrics([record])
    assert m['accuracy_per_gib_system_ram']==1
    assert m['accuracy_per_billion_parameters']==0.5
    assert m['per_gpu_peak_used_mib']=={'a':100,'b':200}
    missing=efficiency_metrics([record,{'score':0}])
    assert missing['accuracy_per_gib_system_ram'] is None and missing['accuracy_per_billion_parameters'] is None
    assert missing['per_gpu_peak_used_mib']=={}

def test_history_diagnostics_and_exports(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'ROOT',tmp_path)
    monkeypatch.setattr(core,'DB',tmp_path/'lab.sqlite3')
    with TestClient(app,base_url='http://127.0.0.1') as c:
        for i in range(3):
            core.put('run',str(i),{'id':str(i),'model':'fixture','response':'full evidence','score':1})
        core.put('attempt','a',{'id':'a','status':'error'})
        page=c.get('/api/runs/page?limit=2').json()
        assert page['total']==4 and len(page['items'])==2
        assert 'response' not in page['items'][1]
        assert c.get('/api/runs/detail/run/2').json()['response']=='full evidence'
        assert c.get('/api/runs/detail/endpoint/ollama').status_code==404
        assert c.get('/api/runs/page?limit=201').status_code==400
        assert len(c.get('/api/export.json').json())==4
        d=c.get('/api/diagnostics').json()
        assert d['database_counts']['run']==3 and d['version']==VERSION
        assert c.get('/api/version').json()['version']==VERSION

from lab import managed
from unittest.mock import patch,Mock

def test_managed_arguments_loopback_and_no_shell():
    args=managed.arguments('/usr/bin/llama-server','a model.gguf',18081,8192,4)
    assert args==['/usr/bin/llama-server','-m','a model.gguf','--host','127.0.0.1','--port','18081','-c','8192','-ngl','4']
    with pytest.raises(ValueError): managed.arguments('llama-server','a',80,8192,4)
    with pytest.raises(ValueError): managed.arguments('llama-server','a',18081,8192,-1)

def test_managed_stop_only_owned_child(monkeypatch,tmp_path):
    from lab import core
    monkeypatch.setattr(core,'ROOT',tmp_path)
    monkeypatch.setattr(core,'DB',tmp_path/'managed.sqlite3')
    monkeypatch.setattr(managed,'STATE',{})
    core.init()
    child=Mock(); child.poll.return_value=None
    monkeypatch.setattr(managed,'CHILD',child)
    managed.stop()
    child.terminate.assert_called_once()
    child.wait.assert_called_once_with(timeout=10)
    assert not managed.status()['running']

def test_managed_model_changed_rejected(tmp_path):
    p=tmp_path/'model.gguf'; p.write_bytes(b'abc'); st=p.stat()
    model={'source':'local-gguf','local_directory':str(tmp_path),'files':[{'path':str(p),'size':st.st_size,'mtime_ns':st.st_mtime_ns}]}
    assert managed.model_path(model)==p
    p.write_bytes(b'different')
    with pytest.raises(ValueError,match='changed'): managed.model_path(model)

def test_managed_stale_generation_rejected(monkeypatch):
    child=Mock(); child.poll.return_value=None
    monkeypatch.setattr(managed,'CHILD',child)
    monkeypatch.setattr(managed,'STATE',{'status':'ready','generation':'new','port':18081})
    monkeypatch.setattr(managed,'owns_listener',lambda port:True)
    ep={'id':managed.ENDPOINT,'managed':True,'generation':'old','url':'http://127.0.0.1:18081/v1'}
    with pytest.raises(ValueError,match='no longer'): managed.require_owned(ep)
    managed.require_owned({**ep,'generation':'new'})

def test_experiment_separate_measurements_and_cleanup():
    from lab import experiments
    launch={'exact_model_id':'fixture','startup_s':2,'generation':'fixture-generation'}
    result={'reported_model':'fixture','completion_tokens':1,'response':'4','ttft_s':0.1,'finish_reason':'stop'}
    with patch('lab.managed.status',return_value={'running':False}),patch('lab.managed.start',return_value=launch),patch('lab.managed.require_owned'),patch('lab.managed.stop') as stop,patch('lab.core.get',return_value={'generation':'fixture-generation'}),patch('lab.core.put') as put,patch('lab.experiments.prepare',return_value={'verified':True}),patch('lab.experiments.after',return_value={'verified':True}),patch('lab.experiments.infer',return_value=result) as infer:
        r=experiments.cold_warm({}, {'context':8192,'max_tokens':16},0,18081,'Return 4.')
        assert r['status']=='completed'
        assert [m['phase'] for m in r['measurements']]==['fresh-process-first-request','resident-process-repeat']
        assert infer.call_count==2
        stop.assert_called_once_with(expected_generation='fixture-generation')
        assert put.call_args.args[0]=='experiment'

from lab.quantization import filename_quantization

@pytest.mark.parametrize('name,expected',[
    ('model-Q4_K_M.gguf','Q4_K_M'),
    ('model-IQ2_XXS-00001-of-00002.gguf','IQ2_XXS'),
    ('model-TQ1_0.gguf','TQ1_0'),
    ('model-MXFP4.gguf','MXFP4'),
    ('model-NVFP4.gguf','NVFP4'),
    ('model-q8_0.gguf','Q8_0'),
    ('model-BF16.gguf','BF16'),
    ('/Q4_K_M-directory/model.gguf',None),
    ('model-unknown.gguf',None),
])
def test_quantization_filename_hints(name,expected):
    assert filename_quantization(name)==expected

def test_stale_managed_scan_never_contacts_backend(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'ROOT',tmp_path)
    monkeypatch.setattr(core,'DB',tmp_path/'lab.sqlite3')
    with TestClient(app,base_url='http://127.0.0.1') as c:
        core.put('endpoint',managed.ENDPOINT,{'id':managed.ENDPOINT,'type':'openai','backend':'llamacpp','url':'http://127.0.0.1:18081/v1','managed':True,'generation':'stale'})
        with patch('lab.app.inventory_v2') as inventory:
            assert c.post('/api/installed/'+managed.ENDPOINT,json={}).status_code==409
            inventory.assert_not_called()

def test_experiment_cancellation_preserves_record():
    from lab import experiments
    with patch('lab.managed.status',return_value={'running':False}),patch('lab.managed.start') as start,patch('lab.managed.stop') as stop,patch('lab.core.put') as put:
        result=experiments.cold_warm({}, {'context':8192},0,18081,'test',cancel=lambda:True)
        assert result['status']=='cancelled' and not result['measurements']
        start.assert_not_called()
        stop.assert_not_called()
        assert put.call_args.args[2]['status']=='cancelled'

def test_experiment_blocks_queue_and_can_cancel(tmp_path,monkeypatch):
    import importlib
    module=importlib.import_module('lab.app')
    monkeypatch.setattr(core,'ROOT',tmp_path)
    monkeypatch.setattr(core,'DB',tmp_path/'lab.sqlite3')
    with TestClient(app,base_url='http://127.0.0.1') as c:
        module.EXPERIMENT_DONE.clear()
        try:
            assert c.post('/api/jobs',json={}).status_code==409
            assert c.post('/api/managed/experiment/cancel',json={}).json()=={'status':'cancelling'}
            assert module.EXPERIMENT_CANCEL.is_set()
        finally:
            module.EXPERIMENT_DONE.set()
            module.EXPERIMENT_CANCEL.clear()


def test_experiment_blocks_resume(tmp_path,monkeypatch):
    import importlib
    module=importlib.import_module('lab.app')
    monkeypatch.setattr(core,'ROOT',tmp_path)
    monkeypatch.setattr(core,'DB',tmp_path/'lab.sqlite3')
    with TestClient(app,base_url='http://127.0.0.1') as c:
        core.put('job','paused',{'id':'paused','status':'paused','tasks':[]})
        module.EXPERIMENT_DONE.clear()
        try:
            assert c.post('/api/jobs/paused/resume',json={}).status_code==409
            assert core.get('job','paused')['status']=='paused'
        finally:
            module.EXPERIMENT_DONE.set()

def test_queue_rejects_stale_managed_target(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'ROOT',tmp_path)
    monkeypatch.setattr(core,'DB',tmp_path/'lab.sqlite3')
    with TestClient(app,base_url='http://127.0.0.1') as c:
        core.put('endpoint',managed.ENDPOINT,{'id':managed.ENDPOINT,'type':'openai','backend':'llamacpp','url':'http://127.0.0.1:18081/v1','managed':True,'generation':'stale'})
        response=c.post('/api/jobs',json={'targets':[{'endpoint':managed.ENDPOINT,'model':'fixture'}]})
        assert response.status_code==409
        assert not core.rows('job')
