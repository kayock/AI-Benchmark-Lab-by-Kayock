from contextlib import asynccontextmanager
from urllib.parse import urlparse
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from .core import *
from .bench import *
from .upgrade import ranked_recommendations, discover_v2, TASK_CATEGORIES, PRECISION, enrich_model
from .rankings import leaderboard_data, csv_runs, stored_leaderboard, csv_chunks, json_chunks
import logging
import tempfile
from .adapters import inventory_v2, kind
from itertools import product
from fastapi.responses import Response
from .process_lock import data_lock
from .version import VERSION

EXPERIMENT_CANCEL=threading.Event()
EXPERIMENT_DONE=threading.Event()
EXPERIMENT_DONE.set()
BACKEND_OPERATION=threading.Event()

def require_idle_backend():
    if BACKEND_OPERATION.is_set() or not EXPERIMENT_DONE.is_set() or WORKER_ACTIVE.is_set() or has_active_jobs():
        raise HTTPException(409,'Finish active benchmarks, experiments and model operations first')

@asynccontextmanager
async def lifespan(app):
    with data_lock():
        init()
        recover_jobs()
        recover_downloads()
        if not rows('endpoint'):
            for i,t,u in [('ollama','ollama','http://127.0.0.1:11434'),('lmstudio','openai','http://127.0.0.1:1234/v1'),('llamacpp','openai','http://127.0.0.1:8080/v1')]: put('endpoint',i,dict(id=i,type=t,url=u))
        stop_worker=threading.Event(); worker=threading.Thread(target=run_queue,args=(stop_worker,),daemon=True); worker.start()
        try: yield
        finally:
            stop_worker.set(); WAKE.set()
            DOWNLOAD_CANCEL.set()
            EXPERIMENT_CANCEL.set()
            worker.join()
            EXPERIMENT_DONE.wait()
            with DOWNLOAD_GUARD: download_worker=DOWNLOAD_THREAD
            if download_worker is not None: download_worker.join()
            from .managed import stop as stop_managed
            stop_managed()
            recover_jobs()
app=FastAPI(title='AI Benchmark Lab',version=VERSION,lifespan=lifespan)
@app.middleware('http')
async def local_guard(request:Request,call_next):
    host=request.headers.get('host','').split(':')[0]
    if host not in ('localhost','127.0.0.1'): return JSONResponse({'detail':'Local host required'},403)
    if request.method not in ('GET','HEAD'):
        origin=request.headers.get('origin')
        if origin:
            try:
                parsed=urlparse(origin)
                valid=parsed.scheme==request.url.scheme and parsed.netloc==request.headers.get('host') and not parsed.path and not parsed.query and not parsed.fragment
            except ValueError: valid=False
            if not valid: return JSONResponse({'detail':'Origin mismatch'},403)
    return await call_next(request)
@app.exception_handler(requests.RequestException)
async def network_error(request,exc): return JSONResponse({'detail':str(exc)},502)
STATIC_DIR=Path(__file__).resolve().parent.parent/'static'

@app.get('/')
def index(): return FileResponse(STATIC_DIR/'index.html',headers={'Cache-Control':'no-cache'})

@app.get('/static/dashboard.css',include_in_schema=False)
def dashboard_css(): return FileResponse(STATIC_DIR/'dashboard.css',media_type='text/css',headers={'Cache-Control':'no-cache'})

@app.get('/static/dashboard.js',include_in_schema=False)
def dashboard_js(): return FileResponse(STATIC_DIR/'dashboard.js',media_type='text/javascript',headers={'Cache-Control':'no-cache'})
@app.get('/api/hardware')
def hw():
    h=hardware(); put('hardware',fingerprint({'cpu':h['cpu'],'gpus':[g['id'] for g in h['gpus']]}),h); return h
@app.get('/api/endpoints')
def endpoints(): return rows('endpoint')
@app.post('/api/endpoints')
def add_endpoint(body:dict):
    import re
    if body.get('id')=='lab-managed-llamacpp': raise HTTPException(400,'Reserved managed endpoint ID')
    raw=body.get('url'); t=body.get('type'); i=body.get('id')
    if not isinstance(raw,str) or not isinstance(i,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',i) or t not in ('ollama','openai','lmstudio','llamacpp'):
        raise HTTPException(400,'Invalid endpoint')
    try:
        u=urlparse(raw.strip()); port=u.port
        if u.scheme not in ('http','https') or not u.hostname or u.username is not None or u.password is not None or u.query or u.fragment or any(c.isspace() for c in u.netloc) or port==0:
            raise ValueError('Invalid URL')
    except ValueError:
        raise HTTPException(400,'Invalid endpoint URL')
    backend=t if t!='openai' else body.get('backend',{'lmstudio':'lmstudio','llamacpp':'llamacpp'}.get(i,'openai'))
    url=raw.strip().rstrip('/')
    if backend in ('llamacpp','lmstudio','openai') and not u.path.rstrip('/'):
        url+='/v1'
    ep=dict(id=i,type='openai' if t in ('lmstudio','llamacpp') else t,url=url,key_env=body.get('key_env','LAB_UNUSED_KEY'),backend=backend)
    if ep['backend'] not in ('ollama','openai','lmstudio','llamacpp') or (ep['type']=='ollama')!=(ep['backend']=='ollama'): raise HTTPException(400,'Invalid backend adapter')
    if not valid_key_env(ep['key_env']): raise HTTPException(400,'Invalid credential variable; use LAB_API_KEY_*')
    with LOCK:
        require_idle_backend()
        put('endpoint',i,ep)
    return ep
@app.get('/api/preflight/{id}')
def preflight(id:str):
    from .preflight import inspect
    ep=get('endpoint',id)
    if not ep: raise HTTPException(404,'Endpoint not found')
    if ep.get('managed'):
        from .managed import require_owned
        from .managed import LOCK as MANAGED_LOCK
        with MANAGED_LOCK:
            try: require_owned(ep)
            except ValueError as exc: raise HTTPException(409,str(exc))
            return inspect(ep)
    return inspect(ep)
@app.post('/api/installed/{id}')
def scan(id:str):
    with LOCK:
        ep=get('endpoint',id)
        if not ep: raise HTTPException(404,'Endpoint not found')
        require_idle_backend()
        BACKEND_OPERATION.set()
    try:
        if ep.get('managed'):
            from .managed import LOCK as MANAGED_LOCK, require_owned
            with MANAGED_LOCK:
                try: require_owned(ep)
                except ValueError as exc: raise HTTPException(409,str(exc))
                return reconcile_inventory(ep,inventory_v2(ep))
        return reconcile_inventory(ep,inventory_v2(ep))
    except ValueError as exc:
        raise HTTPException(502,str(exc))
    finally:
        BACKEND_OPERATION.clear()
@app.get('/api/discover')
def search(q:str): return discover_v2(q)
@app.get('/api/discover/ollama')
def discover_ollama(tag:str):
    from .ollama_catalog import lookup
    try: return lookup(tag)
    except ValueError as exc: raise HTTPException(400,str(exc))
@app.post('/api/model-metadata')
def model_metadata(body:dict):
    if not isinstance(body.get('id'),str): raise HTTPException(400,'Catalog ID required')
    m=get('model',body['id'])
    if not m: raise HTTPException(404,'Unknown catalog entry')
    try: return enrich_model(m)
    except ValueError as e: raise HTTPException(400,str(e))
@app.post('/api/local-models/scan')
def local_model_scan(body:dict):
    from .local_models import scan_local
    if body.get('confirm') is not True: raise HTTPException(400,'Explicit directory scan confirmation required')
    try: return scan_local(body.get('directory'))
    except (OSError,ValueError) as exc: raise HTTPException(400,str(exc))
@app.get('/api/models')
def models(): return rows('model')
@app.get('/api/recommend')
def recommendations(context:int=4096,kv_mib:int|None=None,workload:str='conversation',precision:str='f16',placement:str='gpu'):
    if not 1<=context<=2000000 or (kv_mib is not None and kv_mib<0) or workload not in TASK_CATEGORIES or precision not in PRECISION or placement not in ('cpu','gpu'): raise HTTPException(400,'Invalid recommendation options')
    from .upgrade import managed_recommendation_models
    return ranked_recommendations(managed_recommendation_models(rows('model')),hardware(),[],workload,context,precision,placement,kv_mib*2**20 if kv_mib is not None else None,groups=stored_leaderboard())
@app.get('/api/cases')
def cases(): return CASES
def validate_settings(s):
    allowed={'temperature','context','max_tokens','timeout','seed','num_gpu','num_thread','num_batch','flash_attention','eval_batch_size','offload_kv_cache_to_gpu','kv_precision','kv_placement','tensor_split','gpu_offload'}
    if not isinstance(s,dict) or set(s)-allowed: raise HTTPException(400,'Unknown or internal setting')
    for k,default,low,high in [('context',4096,1,2000000),('max_tokens',256,1,100000),('timeout',180,1,7200)]:
        v=s.get(k,default)
        if type(v)!=int or not low<=v<=high: raise HTTPException(400,'Invalid '+k)
    for k in ('num_gpu','num_thread','num_batch','eval_batch_size','seed'):
        if k in s and (type(s[k])!=int or s[k]<0): raise HTTPException(400,'Invalid '+k)
    for k in ('flash_attention','offload_kv_cache_to_gpu'):
        if k in s and type(s[k])!=bool: raise HTTPException(400,'Invalid '+k)
    if 'kv_precision' in s and (not isinstance(s['kv_precision'],str) or s['kv_precision'] not in PRECISION): raise HTTPException(400,'Invalid kv_precision')
    if 'kv_placement' in s and s['kv_placement'] not in ('cpu','gpu'): raise HTTPException(400,'Invalid kv_placement')
    if 'gpu_offload' in s and type(s['gpu_offload']) is not bool: raise HTTPException(400,'Invalid gpu_offload')
    if 'tensor_split' in s:
        split=s['tensor_split']
        if not isinstance(split,list) or not split or not all(type(v) in (int,float) and 0<=v< float('inf') for v in split) or not any(v>0 for v in split): raise HTTPException(400,'Invalid tensor_split')
    if type(s.get('temperature',0)) not in (int,float) or not 0<=s.get('temperature',0)<=2: raise HTTPException(400,'Invalid temperature')
    return {'temperature':0,'context':4096,'max_tokens':256,'timeout':180,**s}
@app.post('/api/jobs')
def queue(body:dict):
    with LOCK:
        if BACKEND_OPERATION.is_set() or not EXPERIMENT_DONE.is_set(): raise HTTPException(409,'Backend operation in progress')
        return _queue(body)

def ordered_suite(suite,seed,trial):
    """Stable seeded ordering, identical across targets; no global RNG state."""
    if seed is None: return list(suite)
    return [case for i,case in sorted(enumerate(suite),key=lambda pair:fingerprint(['case-order-v1',seed,trial,pair[0],list(pair[1])]))]

def _queue(body:dict):
    targets=body.get('targets',[]); settings=body.get('settings',{}); mode=body.get('mode','quick'); trials=body.get('trials',1); custom=body.get('cases',[])
    if not isinstance(targets,list) or not targets or type(trials)!=int or not 1<=trials<=20 or mode not in ('quick','standard','extended','custom') or not isinstance(settings,dict): raise HTTPException(400,'Targets and 1–20 trials required')
    suite=[next(c for c in CASES_V2 if c[0]==cat) for cat in ('math','coding','debugging','logic','instruction','context','tool_execution')] if mode=='quick' else CASES_V2 if mode in ('standard','extended') else custom
    if not isinstance(suite,(list,tuple)) or not suite or any(not isinstance(c,(list,tuple)) or len(c)!=3 or not isinstance(c[0],str) or not isinstance(c[1],str) or not c[1] or (c[2] is not None and not isinstance(c[2],str)) for c in suite): raise HTTPException(400,'Invalid cases')
    if any(len(c[1])>1_000_000 or (c[2] is not None and len(c[2])>100_000) for c in suite): raise HTTPException(400,'Case exceeds size limit')
    if len(targets)*len(suite)*trials*(3 if mode=='extended' else 1)>20000: raise HTTPException(400,'Queue too large')
    if sum(len(c[0])+len(c[1])+len(c[2] or '') for c in suite)*len(targets)*trials*(3 if mode=='extended' else 1)>32*1024*1024: raise HTTPException(400,'Total queued case text exceeds limit')
    order_seed=body.get('order_seed')
    if order_seed is not None and (type(order_seed) is not int or not 0<=order_seed<=2**32-1): raise HTTPException(400,'Invalid order_seed')
    tasks=[]
    trial_count=trials*(3 if mode=='extended' else 1)
    orders=[ordered_suite(suite,order_seed,trial) for trial in range(trial_count)]
    for t in targets:
        if not isinstance(t,dict) or not isinstance(t.get('endpoint'),str) or not isinstance(t.get('model'),str) or not t['model'] or len(t['model'])>512 or not isinstance(t.get('settings',{}),dict): raise HTTPException(400,'Unknown target')
        ep=get('endpoint',t['endpoint'])
        if not ep: raise HTTPException(400,'Unknown target')
        if ep.get('managed'):
            from .managed import require_owned
            try: require_owned(ep)
            except ValueError as exc: raise HTTPException(409,str(exc))
        # Bind all tasks for this target to one validated endpoint snapshot.
        validated=validate_settings({**settings,**t.get('settings',{})})
        endpoint_fingerprint=fingerprint(ep)
        for trial,order in enumerate(orders):
            for case in order:
                tasks.append(dict(endpoint=t['endpoint'],model=t['model'],case=case,settings=dict(validated),trial=trial,endpoint_fingerprint=endpoint_fingerprint))
    if len(tasks)>20000: raise HTTPException(400,'Queue too large')
    jid=str(uuid.uuid4()); job=dict(id=jid,status='queued',tasks=tasks,created=now(),version=VERSION,mode=mode,trials=trials,epoch=0,order_seed=order_seed,order_policy='case-order-v1' if order_seed is not None else 'canonical-v1'); put('job',jid,job); WAKE.set(); return job
@app.post('/api/optimization')
def optimization(body:dict):
    if not isinstance(body.get('endpoint'),str): raise HTTPException(400,'Endpoint ID required')
    ep=get('endpoint',body['endpoint']); model=body.get('model'); matrix=body.get('matrix'); base=body.get('settings',{})
    if not ep or not isinstance(model,str) or not model or not isinstance(matrix,dict) or not matrix or not isinstance(base,dict): raise HTTPException(400,'Endpoint, exact model, settings and nonempty matrix required')
    supported={'lmstudio':{'context','flash_attention','eval_batch_size','offload_kv_cache_to_gpu'},'ollama':{'context'},'llamacpp':set()}.get(kind(ep),set())
    if set(matrix)-supported or any(not isinstance(v,list) or not v or len(v)>8 for v in matrix.values()): raise HTTPException(400,'Matrix contains unsupported or invalid runtime controls; llama.cpp settings must be configured externally')
    import math
    if math.prod(len(v) for v in matrix.values())>24: raise HTTPException(400,'At most 24 configurations per sweep')
    configs=[validate_settings({**base,**dict(zip(matrix,values))}) for values in product(*matrix.values())]
    if len({fingerprint(x) for x in configs})!=len(configs): raise HTTPException(400,'Duplicate optimization settings')
    # Hold the worker lock until the optimization flag is persisted; no inference can begin unverified.
    with LOCK:
        if get('endpoint',ep['id'])!=ep: raise HTTPException(409,'Endpoint changed; retry optimization')
        job=queue({'mode':body.get('mode','quick'),'trials':body.get('trials',1),'order_seed':body.get('order_seed'),'cases':body.get('cases',[]),'targets':[{'endpoint':ep['id'],'model':model,'settings':c} for c in configs]})
        job['optimization']=True; put('job',job['id'],job)
    return job
@app.get('/api/jobs')
def jobs(summary:bool=False):
    if not summary: return rows('job')
    # SQLite projects scalar fields rather than transferring full task payloads.
    with transaction() as c:
        result=c.execute("""SELECT id,json_extract(body,'$.status') AS status,
          json_extract(body,'$.optimization') AS optimization,
          json_array_length(body,'$.tasks') AS task_count,
          json_extract(body,'$.failed_tasks') AS failed_tasks,
          json_extract(body,'$.created') AS created,
          json_extract(body,'$.error') AS error,
          json_extract(body,'$.cleanup_error') AS cleanup_error
          FROM records WHERE kind='job' ORDER BY rowid DESC""").fetchall()
    return [dict(r) for r in result]

@app.post('/api/jobs/{id}/{action}')
def control(id:str,action:str):
    with LOCK:
        if action=='resume' and (BACKEND_OPERATION.is_set() or not EXPERIMENT_DONE.is_set()):
            raise HTTPException(409,'Managed experiment in progress')
        try: return transition(id,action)
        except KeyError: raise HTTPException(404,'Job not found')
        except ValueError: raise HTTPException(409,'Invalid transition')
@app.get('/api/runs')
def runs(): return rows('run')+rows('attempt')

@app.get('/api/runs/page')
def runs_page(limit:int=50, offset:int=0):
    if not 1<=limit<=200 or not 0<=offset<=10000000:
        raise HTTPException(400,'Invalid history page')
    with transaction() as c:
        total=c.execute("SELECT count(*) FROM records WHERE kind IN ('run','attempt')").fetchone()[0]
        records=c.execute("""SELECT id,kind,json_extract(body,'$.model') AS model,
           json_extract(body,'$.category') AS category,json_extract(body,'$.status') AS status,
           json_extract(body,'$.verification') AS verification,json_extract(body,'$.score') AS score,
           json_extract(body,'$.ttft_s') AS ttft_s,json_extract(body,'$.generation_tps') AS generation_tps,
           json_extract(body,'$.total_s') AS total_s
           FROM records WHERE kind IN ('run','attempt') ORDER BY rowid DESC LIMIT ? OFFSET ?""",(limit,offset)).fetchall()
    return {'total':total,'offset':offset,'limit':limit,'items':[dict(r) for r in records]}

@app.get('/api/runs/detail/{kind}/{id}')
def run_detail(kind:str,id:str):
    if kind not in ('run','attempt'): raise HTTPException(404,'Unknown record type')
    result=get(kind,id)
    if result is None: raise HTTPException(404,'Unknown result')
    return result

class HistoryExportResponse(FileResponse):
    """Own the temporary export through the entire ASGI response lifecycle."""
    async def __call__(self,scope,receive,send):
        # Do not permit server path-send extensions to retain a pathname
        # beyond the lifetime of this response.
        scope={**scope,'extensions':{k:v for k,v in scope.get('extensions',{}).items()
                                      if k!='http.response.pathsend'}}
        try:
            await super().__call__(scope,receive,send)
        finally:
            try: Path(self.path).unlink(missing_ok=True)
            except OSError: logging.getLogger(__name__).warning('Temporary export cleanup failed')

def history_export(encoder,media_type,filename):
    # Finish the snapshot before sending response headers. A failed encoder
    # cannot deliver a successful but truncated export; slow clients do not
    # hold a database read transaction. Temporary storage is bounded by disk.
    path=None
    try:
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',newline='',prefix='lab-export-',delete=False) as f:
            path=Path(f.name)
            with closing(history_records()) as records:
                for chunk in encoder(records): f.write(chunk)
        return HistoryExportResponse(path,media_type=media_type,filename=filename,
                                     headers={'Cache-Control':'no-store'})
    except BaseException:
        if path is not None: path.unlink(missing_ok=True)
        raise

@app.get('/api/export.json')
def export_json():
    return history_export(json_chunks,'application/json','benchmark-results.json')

@app.get('/api/diagnostics')
def diagnostics():
    from .adapters import kind
    with transaction() as c:
        counts={r[0]:r[1] for r in c.execute('SELECT kind,count(*) FROM records GROUP BY kind')}
    return {'version':app.version,'python':platform.python_version(),'platform':platform.system(),
            'database_counts':counts,'endpoints':[{'id':e['id'],'backend':kind(e)} for e in rows('endpoint')],
            'download_status':download_status().get('status','idle'),
            'runtime_executables':{x:bool(shutil.which(x)) for x in ('ollama','llama-server','lms')},
            'note':'Local inspection only; endpoint connectivity is checked separately via preflight.'}

@app.get('/api/leaderboard')
def leaderboard():
    return stored_leaderboard()
@app.get('/api/export.csv')
def export_csv(): return history_export(csv_chunks,'text/csv','benchmark-results.csv')
@app.get('/api/version')
def version(): return {'version':VERSION}
def pull_events(ep,model):
    """Emit bounded validated NDJSON and an explicit lab terminal outcome."""
    from .network import backend_request,bounded_lines
    def event(data): return (json.dumps(data,allow_nan=False)+'\n').encode('utf-8')
    try:
        with backend_request(ep,'POST',endpoint_url(ep['url'],'/api/pull'),headers=headers(ep),json={'model':model,'stream':True},stream=True,timeout=(10,300)) as r:
            for line in bounded_lines(r,max_line=65536):
                if not line.strip(): continue
                data=strict_json(line)
                if not isinstance(data,dict): raise ValueError('Invalid pull event')
                if 'lab_terminal' in data: raise ValueError('Reserved pull event field')
                if data.get('error'): raise ValueError('Backend reported pull failure: '+str(data['error'])[:500])
                if data.get('status')=='success':
                    yield event(data)
                    break
                yield event(data)
            else: raise ValueError('Pull ended without backend success event')
        yield event({'lab_terminal':'success'})
    except Exception as exc:
        yield event({'lab_terminal':'error','error':str(exc)[:500]})

@app.post('/api/ollama/{id}/pull')
def pull(id:str,body:dict):
    from fastapi.responses import StreamingResponse
    with LOCK:
        ep=get('endpoint',id)
        if not ep or ep['type']!='ollama' or body.get('confirm') is not True or not isinstance(body.get('model'),str) or not body['model']:
            raise HTTPException(400,'Confirmed Ollama model required')
        require_idle_backend()
        BACKEND_OPERATION.set()
    stream=pull_events(ep,body['model'])
    class ReservedStream(StreamingResponse):
        async def __call__(self,scope,receive,send):
            try: await super().__call__(scope,receive,send)
            finally:
                # Starlette's synchronous iterator awaits each worker read.
                # Close the generator before releasing the backend reservation.
                try: stream.close()
                finally: BACKEND_OPERATION.clear()
    return ReservedStream(stream,media_type='application/x-ndjson')

@app.post('/api/ollama/{id}/delete')
def delete(id:str,body:dict):
    from .network import backend_request
    with LOCK:
        ep=get('endpoint',id)
        if not ep or ep['type']!='ollama' or body.get('confirm') is not True or not isinstance(body.get('model'),str) or not body['model']:
            raise HTTPException(400,'Confirmed Ollama model required')
        require_idle_backend()
        BACKEND_OPERATION.set()
    try:
        with backend_request(ep,'DELETE',endpoint_url(ep['url'],'/api/delete'),headers=headers(ep),json={'model':body['model']},timeout=30,stream=True): pass
        key=id+':'+body['model']; m=get('model',key)
        if m: put('model',key,{**m,'installed':False,'inventory_missing':now()})
        return {'deleted':True}
    finally: BACKEND_OPERATION.clear()

# One active download per application process. Partial files survive cancellation.
DOWNLOAD_GUARD=threading.Lock()
DOWNLOAD_STATE={}
DOWNLOAD_CANCEL=threading.Event()
DOWNLOAD_THREAD=None

def recover_downloads():
    with DOWNLOAD_GUARD:
        DOWNLOAD_STATE.clear()
        for record in rows('download'):
            if record.get('status') in ('running','cancelling'):
                record.update(status='interrupted',finished=now(),error='Application stopped before transfer finished; partial files retained')
                put('download',record['transfer_id'],record)

def persist_download():
    put('download',DOWNLOAD_STATE['transfer_id'],dict(DOWNLOAD_STATE))

@app.post('/api/downloads/start')
def start_download(body:dict):
    global DOWNLOAD_THREAD
    from .downloads import download_model
    model_id=body.get('id')
    if body.get('confirm') is not True or not isinstance(model_id,str):
        raise HTTPException(400,'Explicit download confirmation and catalog ID required')
    model=get('model',model_id)
    if not model or model.get('source')!='huggingface':
        raise HTTPException(404,'Discovered Hugging Face model required')
    with DOWNLOAD_GUARD:
        if DOWNLOAD_STATE.get('status') in ('running','cancelling'):
            raise HTTPException(409,'A download is already active')
        DOWNLOAD_CANCEL.clear()
        DOWNLOAD_STATE.clear()
        DOWNLOAD_STATE.update(id=model_id,transfer_id=str(uuid.uuid4()),status='running',progress=None,started=now())
        persist_download()
        last_saved=0
        def progress(event):
            nonlocal last_saved
            with DOWNLOAD_GUARD:
                DOWNLOAD_STATE['progress']=event
                if time.monotonic()-last_saved>=2 or event.get('verified'):
                    persist_download(); last_saved=time.monotonic()
        def work():
            try:
                result=download_model(model,progress,DOWNLOAD_CANCEL.is_set)
                update={'status':'completed','result':result}
            except InterruptedError:
                update={'status':'cancelled'}
            except Exception as exc:
                update={'status':'error','error':str(exc)}
            with DOWNLOAD_GUARD:
                DOWNLOAD_STATE.update(update,finished=now())
                persist_download()
        DOWNLOAD_THREAD=threading.Thread(target=work,daemon=True)
        DOWNLOAD_THREAD.start()
        return dict(DOWNLOAD_STATE)

@app.get('/api/downloads/status')
def download_status():
    with DOWNLOAD_GUARD: return dict(DOWNLOAD_STATE)

@app.get('/api/downloads/history')
def download_history(limit:int=50,offset:int=0):
    if not 1<=limit<=200 or not 0<=offset<=10000000: raise HTTPException(400,'Invalid history page')
    with transaction() as c:
        total=c.execute("SELECT count(*) FROM records WHERE kind='download'").fetchone()[0]
        records=c.execute("SELECT body FROM records WHERE kind='download' ORDER BY rowid DESC LIMIT ? OFFSET ?",(limit,offset)).fetchall()
    return {'total':total,'items':[json.loads(r[0]) for r in records],'limit':limit,'offset':offset}

@app.post('/api/downloads/cancel')
def cancel_download():
    with DOWNLOAD_GUARD:
        if DOWNLOAD_STATE.get('status') not in ('running','cancelling'):
            raise HTTPException(409,'No active download')
        DOWNLOAD_CANCEL.set()
        DOWNLOAD_STATE['status']='cancelling'
        persist_download()
        return dict(DOWNLOAD_STATE)

@app.post('/api/downloads/reset')
def reset_download(body:dict):
    from .downloads import reset_partials
    if body.get('confirm') is not True or not isinstance(body.get('id'),str):
        raise HTTPException(400,'Explicit partial reset confirmation required')
    model=get('model',body['id'])
    if not model: raise HTTPException(404,'Unknown catalog entry')
    with DOWNLOAD_GUARD:
        if DOWNLOAD_STATE.get('status') in ('running','cancelling'):
            raise HTTPException(409,'Cancel active transfer before resetting partial files')
        try: return reset_partials(model)
        except (ValueError,OSError) as exc: raise HTTPException(400,str(exc))

@app.get('/api/managed/status')
def managed_status():
    from .managed import status
    return {**status(),'experiment_active':not EXPERIMENT_DONE.is_set(),'experiment_cancelling':not EXPERIMENT_DONE.is_set() and EXPERIMENT_CANCEL.is_set()}

@app.post('/api/managed/start')
def managed_start(body:dict):
    from .managed import start
    if body.get('confirm') is not True or not isinstance(body.get('id'),str):
        raise HTTPException(400,'Explicit managed launch confirmation required')
    with LOCK:
        if BACKEND_OPERATION.is_set() or not EXPERIMENT_DONE.is_set() or WORKER_ACTIVE.is_set() or has_active_jobs():
            raise HTTPException(409,'Wait until queued benchmarks and experiments finish before launching a server')
        try: return start(get('model',body['id']),body.get('context',4096),body.get('gpu_layers',0),body.get('port',18081))
        except (ValueError,OSError) as exc: raise HTTPException(400,str(exc))

@app.post('/api/managed/stop')
def managed_stop(body:dict):
    from .managed import stop
    if body.get('confirm') is not True: raise HTTPException(400,'Explicit stop confirmation required')
    with LOCK:
        if BACKEND_OPERATION.is_set() or not EXPERIMENT_DONE.is_set() or WORKER_ACTIVE.is_set() or has_active_jobs():
            raise HTTPException(409,'Finish or cancel queued benchmarks and experiments before stopping the managed server')
        return stop()

@app.post('/api/managed/experiment')
def managed_experiment(body:dict):
    from . import managed
    from .experiments import cold_warm
    if body.get('confirm') is not True or not isinstance(body.get('id'),str):
        raise HTTPException(400,'Explicit experiment confirmation required')
    settings=validate_settings(body.get('settings',{}))
    if set(settings)-{'context','max_tokens','temperature','timeout','seed'}:
        raise HTTPException(400,'Unsupported experiment settings')
    with LOCK:
        if BACKEND_OPERATION.is_set() or not EXPERIMENT_DONE.is_set() or WORKER_ACTIVE.is_set() or has_active_jobs() or managed.status()['running']:
            raise HTTPException(409,'Experiment requires idle queue and no running managed server')
        EXPERIMENT_CANCEL.clear()
        EXPERIMENT_DONE.clear()
    try:
        return cold_warm(get('model',body['id']),settings,body.get('gpu_layers',0),body.get('port',18081),body.get('prompt','Return only the number 4.'),cancel=EXPERIMENT_CANCEL.is_set)
    except (ValueError,OSError,RuntimeError) as exc: raise HTTPException(400,str(exc))
    finally:
        EXPERIMENT_DONE.set()

@app.post('/api/experiments/ollama')
def ollama_experiment(body:dict):
    from .experiments import ollama_residency
    if body.get('confirm') is not True or not isinstance(body.get('endpoint'),str) or not isinstance(body.get('model'),str):
        raise HTTPException(400,'Explicit confirmation, endpoint and exact model required')
    settings=validate_settings(body.get('settings',{}))
    if set(settings)-{'context','max_tokens','temperature','timeout','seed'}: raise HTTPException(400,'Unsupported experiment settings')
    with LOCK:
        ep=get('endpoint',body['endpoint'])
        if not ep or kind(ep)!='ollama' or ep.get('type')!='ollama': raise HTTPException(400,'Ollama endpoint required')
        if BACKEND_OPERATION.is_set() or not EXPERIMENT_DONE.is_set() or WORKER_ACTIVE.is_set() or has_active_jobs():
            raise HTTPException(409,'Experiment requires idle queue')
        EXPERIMENT_CANCEL.clear()
        EXPERIMENT_DONE.clear()
    try:
        return ollama_residency(ep,body['model'],settings,body.get('prompt','Return only the number 4.'),allow_unload=body.get('allow_unload') is True,cancel=EXPERIMENT_CANCEL.is_set)
    except ValueError as exc: raise HTTPException(400,str(exc))
    finally: EXPERIMENT_DONE.set()

@app.post('/api/experiments/residency')
def backend_experiment(body:dict):
    from .experiments import backend_residency
    if body.get('confirm') is not True or not isinstance(body.get('endpoint'),str) or not isinstance(body.get('model'),str):
        raise HTTPException(400,'Explicit confirmation, endpoint and exact model required')
    settings=validate_settings(body.get('settings',{}))
    if set(settings)-{'context','max_tokens','temperature','timeout'}: raise HTTPException(400,'Unsupported residency settings')
    with LOCK:
        ep=get('endpoint',body['endpoint'])
        if not ep or kind(ep) not in ('lmstudio','llamacpp') or ep.get('managed'):
            raise HTTPException(400,'External LM Studio or llama.cpp router required')
        if BACKEND_OPERATION.is_set() or not EXPERIMENT_DONE.is_set() or WORKER_ACTIVE.is_set() or has_active_jobs():
            raise HTTPException(409,'Experiment requires idle queue')
        EXPERIMENT_CANCEL.clear()
        EXPERIMENT_DONE.clear()
    try:
        return backend_residency(ep,body['model'],settings,body.get('prompt','Return only the number 4.'),cancel=EXPERIMENT_CANCEL.is_set)
    except ValueError as exc: raise HTTPException(400,str(exc))
    finally: EXPERIMENT_DONE.set()

@app.post('/api/managed/experiment/cancel')
def cancel_experiment():
    with LOCK:
        if EXPERIMENT_DONE.is_set(): raise HTTPException(409,'No active experiment')
        EXPERIMENT_CANCEL.set()
        return {'status':'cancelling'}

@app.get('/api/managed/experiments')
def managed_experiments():
    return rows('experiment')
