"""Explicitly launched, loopback-only llama.cpp child process.

Never attach to, signal, or adopt an existing process. No shell or arbitrary
command-line flags. A local catalog model must still match its scanned files.
"""
import socket
import uuid
import subprocess
import threading
import time
from pathlib import Path
from . import core

LOCK=threading.RLock()
CHILD=None
STATE={}
ENDPOINT='lab-managed-llamacpp'
RECORD='managed-process'

def abandoned_record():
    """Check only our persisted identity. Never signal or adopt a prior child."""
    record=core.get(RECORD,'active')
    if not isinstance(record,dict) or record.get('status') not in ('starting','ready','abandoned','unknown'): return None
    if CHILD is not None and CHILD.poll() is None: return None
    try:
        pid=record['pid']; created=record['create_time']
        if type(pid) is not int or pid<=0 or type(created) not in (int,float): raise ValueError('Invalid process identity')
        proc=core.psutil.Process(pid)
        if proc.create_time()!=created or not proc.is_running() or proc.status()==core.psutil.STATUS_ZOMBIE:
            core.put(RECORD,'active',{**record,'status':'exited'})
            return None
    except core.psutil.NoSuchProcess:
        core.put(RECORD,'active',{**record,'status':'exited'})
        return None
    except (core.psutil.Error,OSError,KeyError,ValueError,TypeError):
        return {**record,'status':'unknown','note':'Cannot verify previous child identity; refusing to launch another managed process.'}
    return {**record,'status':'abandoned','note':'Prior child remains alive. No automatic adoption or termination; use its original owner or stop it explicitly outside the lab.'}


def model_path(model):
    if not model or model.get('source')!='local-gguf' or model.get('incomplete_shards') or model.get('metadata_error') or not model.get('files'):
        raise ValueError('Complete scanned local GGUF model required')
    root=Path(model['local_directory']).resolve(strict=True)
    paths=[]
    for item in model['files']:
        p=Path(item['path'])
        if p.is_symlink() or not p.resolve(strict=True).is_relative_to(root) or not p.is_file() or p.suffix.lower()!='.gguf':
            raise ValueError('Unsafe model file')
        stat=p.stat()
        if stat.st_size!=item['size'] or stat.st_mtime_ns!=item['mtime_ns']:
            raise ValueError('Model changed; rescan before launching')
        paths.append(p.resolve())
    return paths[0]

def arguments(executable,path,port,context,gpu_layers):
    if type(context) is not int or not 1<=context<=2000000 or type(gpu_layers) is not int or not 0<=gpu_layers<=10000:
        raise ValueError('Invalid context or GPU layer count')
    if type(port) is not int or not 1024<=port<=65535:
        raise ValueError('Invalid unprivileged port')
    return [str(executable),'-m',str(path),'--host','127.0.0.1','--port',str(port),'-c',str(context),'-ngl',str(gpu_layers)]

def status():
    with LOCK:
        result=dict(STATE)
        result['running']=CHILD is not None and CHILD.poll() is None
        if CHILD is not None and CHILD.poll() is not None:
            result['exit_code']=CHILD.returncode
        if not result['running']:
            prior=abandoned_record()
            if prior: result['prior_process']=prior; result['status']=prior['status']
        return result

def stop():
    global CHILD
    with LOCK:
        if CHILD is not None:
            if CHILD.poll() is None:
                CHILD.terminate()
                try: CHILD.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    CHILD.kill(); CHILD.wait(timeout=10)
            CHILD=None
            if STATE.get('generation'):
                record=core.get(RECORD,'active')
                if record and record.get('generation')==STATE['generation']:
                    core.put(RECORD,'active',{**record,'status':'stopped'})
        STATE['status']='stopped'
        return status()

def owns_listener(port):
    if CHILD is None or CHILD.poll() is not None: return False
    try:
        return any(c.status==core.psutil.CONN_LISTEN and c.laddr.port==port and c.laddr.ip=='127.0.0.1' for c in core.psutil.Process(CHILD.pid).net_connections(kind='tcp'))
    except (core.psutil.Error,OSError): return False

def require_owned(ep):
    with LOCK:
        if ep.get('id')!=ENDPOINT or not ep.get('managed') or not status()['running'] or STATE.get('status')!='ready' or ep.get('generation')!=STATE.get('generation'):
            raise ValueError('Managed endpoint no longer belongs to a live lab-owned server')
        port=STATE.get('port')
        if ep.get('url') not in (f'http://127.0.0.1:{port}/v1',f'http://127.0.0.1:{port}') or not owns_listener(port):
            raise ValueError('Managed listening socket ownership lost')

def start(model,context,gpu_layers,port,cancel=lambda:False):
    global CHILD
    with LOCK:
        if cancel(): raise InterruptedError('Managed startup cancelled')
        if CHILD is not None and CHILD.poll() is None: raise ValueError('Managed server already running')
        prior=abandoned_record()
        if prior: raise ValueError(prior['note'])
        executable=core.shutil.which('llama-server')
        if not executable: raise ValueError('llama-server executable not found on PATH')
        path=model_path(model)
        args=arguments(executable,path,port,context,gpu_layers)
        if core.get('endpoint',ENDPOINT) and not core.get('endpoint',ENDPOINT).get('managed'):
            raise ValueError('Reserved endpoint ID already in use')
        with socket.socket() as s:
            s.bind(('127.0.0.1',port))
        logdir=core.ROOT/'managed-runtime'; logdir.mkdir(exist_ok=True)
        logfile=logdir/'llama-server.log'
        if logfile.is_symlink() or logdir.is_symlink() or (logfile.exists() and (not logfile.is_file() or logfile.stat().st_nlink!=1)): raise ValueError('Unsafe log destination')
        started=time.monotonic()
        with logfile.open('wb') as log:
            CHILD=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,shell=False)
        STATE.clear(); STATE.update(status='starting',port=port,context=context,gpu_layers=gpu_layers,model_id=model['id'],pid=CHILD.pid,generation=uuid.uuid4().hex)
        ep={'id':ENDPOINT,'type':'openai','backend':'llamacpp','url':f'http://127.0.0.1:{port}/v1','managed':True,'generation':STATE['generation']}
        try:
            STATE['create_time']=core.psutil.Process(CHILD.pid).create_time()
            core.put(RECORD,'active',dict(STATE))
            deadline=started+180
            while time.monotonic()<deadline:
                if cancel(): raise InterruptedError('Managed startup cancelled')
                if CHILD.poll() is not None: raise ValueError('Managed server exited; inspect llama-server.log')
                if not owns_listener(port):
                    time.sleep(.25); continue
                try:
                    # No credentials, proxy environment or redirects on owned loopback.
                    with core.requests.Session() as session:
                        session.trust_env=False
                        base=f'http://127.0.0.1:{port}'
                        r=session.get(base+'/health',timeout=2,allow_redirects=False)
                        if r.status_code==200:
                            models=session.get(base+'/v1/models',timeout=2,allow_redirects=False)
                            if models.status_code==200:
                                ids=[m['id'] for m in models.json().get('data',[]) if m.get('id')]
                                props=session.get(base+'/props',timeout=2,allow_redirects=False)
                                if props.status_code==200 and len(ids)==1:
                                    data=props.json()
                                    actual=(data.get('default_generation_settings') or {}).get('n_ctx',data.get('n_ctx'))
                                    reported=data.get('model_path')
                                    if actual!=context or not reported or Path(reported).resolve()!=path:
                                        raise ValueError('Managed server model/context readback mismatch')
                                    if CHILD.poll() is not None: raise ValueError('Managed server exited during startup')
                                    # Prove that the listening socket belongs to our child.
                                    if not owns_listener(port):
                                        raise ValueError('Cannot establish ownership of managed listening socket')
                                    core.put('endpoint',ENDPOINT,ep)
                                    STATE.update(status='ready',exact_model_id=ids[0],startup_s=time.monotonic()-started)
                                    core.put(RECORD,'active',dict(STATE))
                                    return status()
                except core.requests.RequestException: pass
                time.sleep(.25)
            raise ValueError('Managed server startup deadline exceeded')
        except Exception:
            stop()
            raise
