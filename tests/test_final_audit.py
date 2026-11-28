
import threading
from unittest.mock import patch
from lab import core,bench

def db(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'ROOT',tmp_path)
    monkeypatch.setattr(core,'DB',tmp_path/'lab.sqlite3')
    core.init()

def test_archive_failed_run_atomic_and_idempotent(tmp_path,monkeypatch):
    db(tmp_path,monkeypatch)
    core.put('run','j:0',{'id':'j:0','status':'success'})
    core.put('run','j:1',{'id':'j:1','status':'error','error':'fixture failure'})
    assert not core.archive_failed_run('j:0')
    assert core.archive_failed_run('j:1')
    assert not core.archive_failed_run('j:1')
    assert core.get('run','j:0')['status']=='success'
    assert core.get('run','j:1') is None
    records=core.rows('attempt')
    assert len(records)==1 and records[0]['original_run_id']=='j:1'

def test_retry_retains_success_and_rejects_wrong_model(tmp_path,monkeypatch):
    db(tmp_path,monkeypatch)
    ep={'id':'fixture','type':'openai','url':'http://127.0.0.1:9999/v1'}
    core.put('endpoint','fixture',ep)
    task={'endpoint':'fixture','model':'correct','case':['math','2+2','4'],'settings':{'context':4096,'max_tokens':32}}
    core.put('job','j',{'id':'j','status':'queued','tasks':[task,task]})
    core.put('run','j:0',{'id':'j:0','status':'success','marker':'preserve'})
    core.put('run','j:1',{'id':'j:1','status':'error','error':'prior failure'})
    stop=threading.Event()
    def fake_infer(*args):
        return {'response':'4','reported_model':'wrong','completion_tokens':1,'finish_reason':'stop'}
    original=core.put
    def put(kind,id,body):
        original(kind,id,body)
        if kind=='job' and body.get('status')=='error': stop.set()
    with patch('lab.bench.prepare',return_value={'model':'correct','verified':True}),patch('lab.bench.after',side_effect=lambda ep,model,settings,evidence:evidence),patch('lab.bench.infer',side_effect=fake_infer) as infer,patch('lab.bench.hardware',return_value={}),patch('lab.bench.sample'),patch('lab.bench.summarize',return_value={}),patch('lab.bench.put',side_effect=put):
        worker=threading.Thread(target=bench.run_queue,args=(stop,),daemon=True)
        worker.start()
        try: worker.join(5)
        finally: stop.set(); bench.WAKE.set(); worker.join(5)
    assert not worker.is_alive()
    assert infer.call_count==1
    assert core.get('run','j:0')['marker']=='preserve'
    result=core.get('run','j:1')
    assert result['status']=='error' and result['score'] is None
    assert 'unexpected model identity' in result['error']
    assert len(core.rows('attempt'))==1
