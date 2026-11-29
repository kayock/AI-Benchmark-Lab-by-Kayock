"""Explicitly launched, loopback-only llama.cpp child process.

Never attach to, signal, or adopt an existing process. No shell or arbitrary
command-line flags. A local catalog model must still match its scanned files.
"""
import hashlib
import os
import stat
import socket
import uuid
import subprocess
import threading
import time
from pathlib import Path
from . import core

LOCK=threading.RLock()
CHILD=None
LOG_THREAD=None
LOG_LIMIT=16*1024*1024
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


def open_runtime_log(path):
    # Do not truncate until the opened descriptor has been validated.
    flags=os.O_WRONLY|os.O_CREAT|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0)
    if path.is_symlink(): raise ValueError('Unsafe log destination')
    fd=os.open(path,flags,0o600)
    try:
        info=handle_stat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or path.is_symlink() or file_stamp(info)!=file_stamp(path_stat(path)):
            raise ValueError('Unsafe log destination')
        os.ftruncate(fd,0)
        return os.fdopen(fd,'wb')
    except BaseException:
        os.close(fd)
        raise

def drain_log(stream,log,limit=LOG_LIMIT):
    """Keep a bounded prefix and drain the rest, even after disk write failure."""
    remaining=limit
    try:
        with stream,log:
            while True:
                chunk=stream.read(65536)
                if not chunk: break
                if remaining:
                    try:
                        log.write(chunk[:remaining])
                        remaining-=min(len(chunk),remaining)
                    except OSError:
                        remaining=0
    except OSError:
        pass

def model_paths(model):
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
    return paths

def model_path(model):
    return model_paths(model)[0]

from .file_identity import handle_stat,path_stat

def file_stamp(info):
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)

def content_identity(model,cancel=lambda:False):
    """Hash all scanned shards before launch; check descriptor and path identity."""
    paths=model_paths(model)
    parts=[]
    for path in paths:
        if cancel(): raise InterruptedError('Model identity hashing cancelled')
        h=hashlib.sha256()
        before=file_stamp(path_stat(path))
        with path.open('rb') as stream:
            if file_stamp(handle_stat(stream.fileno()))!=before: raise ValueError('Model changed during identity check')
            while True:
                if cancel(): raise InterruptedError('Model identity hashing cancelled')
                chunk=stream.read(1024*1024)
                if not chunk: break
                h.update(chunk)
            if file_stamp(handle_stat(stream.fileno()))!=before: raise ValueError('Model changed during identity check')
        if file_stamp(path_stat(path))!=before: raise ValueError('Model changed during identity check')
        parts.append({'path':str(path),'stamp':list(before),'sha256':h.hexdigest()})
    combined=parts[0]['sha256'] if len(parts)==1 else hashlib.sha256(b'gguf-shards-v1\0'+b''.join(bytes.fromhex(part['sha256']) for part in parts)).hexdigest()
    result={'digest':combined,'scheme':'sha256' if len(parts)==1 else 'gguf-shards-v1','files':parts}
    verify_content_identity(result)
    return result

def verify_content_identity(identity):
    if not identity or not identity.get('files'): raise ValueError('Managed model content identity unavailable')
    for part in identity['files']:
        path=Path(part['path'])
        if path.is_symlink() or list(file_stamp(path_stat(path)))!=part['stamp']: raise ValueError('Managed model files changed; restart after rescan')
    return identity['digest']

def identity_for(ep,model):
    with LOCK:
        require_owned(ep)
        if STATE.get('exact_model_id')!=model: raise ValueError('Managed model identity mismatch')
        identity=STATE.get('content_identity')
        return {'digest':verify_content_identity(identity),'digest_scheme':identity['scheme']}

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
            result['status']='exited'
        if not result['running']:
            prior=abandoned_record()
            if prior: result['prior_process']=prior; result['status']=prior['status']
        return result

def stop(expected_generation=None):
    global CHILD, LOG_THREAD
    with LOCK:
        if expected_generation is not None and STATE.get('generation')!=expected_generation:
            raise ValueError('Managed cleanup generation changed; refusing stop')
        if CHILD is not None:
            if CHILD.poll() is None:
                CHILD.terminate()
                try: CHILD.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    CHILD.kill(); CHILD.wait(timeout=10)
            CHILD=None
            if LOG_THREAD is not None:
                LOG_THREAD.join(timeout=10)
                LOG_THREAD=None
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
    global CHILD, LOG_THREAD
    with LOCK:
        if cancel(): raise InterruptedError('Managed startup cancelled')
        if CHILD is not None and CHILD.poll() is None: raise ValueError('Managed server already running')
        prior=abandoned_record()
        if prior: raise ValueError(prior['note'])
        executable=core.shutil.which('llama-server')
        if not executable: raise ValueError('llama-server executable not found on PATH')
        path=model_path(model)
        args=arguments(executable,path,port,context,gpu_layers)
        identity=content_identity(model,cancel)
        if cancel(): raise InterruptedError('Managed startup cancelled')
        if core.get('endpoint',ENDPOINT) and not core.get('endpoint',ENDPOINT).get('managed'):
            raise ValueError('Reserved endpoint ID already in use')
        with socket.socket() as s:
            s.bind(('127.0.0.1',port))
        logdir=core.ROOT/'managed-runtime'; logdir.mkdir(exist_ok=True)
        logfile=logdir/'llama-server.log'
        if logfile.is_symlink() or logdir.is_symlink() or (logfile.exists() and (not logfile.is_file() or logfile.stat().st_nlink!=1)): raise ValueError('Unsafe log destination')
        started=time.monotonic()
        log=open_runtime_log(logfile)
        try:
            CHILD=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,shell=False)
        except BaseException:
            log.close()
            raise
        LOG_THREAD=threading.Thread(target=drain_log,args=(CHILD.stdout,log),daemon=True)
        try:
            LOG_THREAD.start()
        except BaseException:
            CHILD.kill(); CHILD.wait()
            CHILD.stdout.close(); log.close()
            CHILD=None; LOG_THREAD=None
            raise
        STATE.clear(); STATE.update(status='starting',port=port,context=context,gpu_layers=gpu_layers,model_id=model['id'],pid=CHILD.pid,generation=uuid.uuid4().hex,content_identity=identity)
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
                        from .network import bounded_json
                        with session.get(base+'/health',timeout=2,allow_redirects=False,stream=True) as r:
                            healthy=r.status_code==200
                        if healthy:
                            with session.get(base+'/v1/models',timeout=2,allow_redirects=False,stream=True) as models:
                                inventory=bounded_json(models,deadline=deadline) if models.status_code==200 else {}
                            if inventory:
                                ids=[m['id'] for m in inventory.get('data',[]) if m.get('id')]
                                with session.get(base+'/props',timeout=2,allow_redirects=False,stream=True) as props:
                                    data=bounded_json(props,deadline=deadline) if props.status_code==200 else None
                                if data is not None and len(ids)==1:
                                    actual=(data.get('default_generation_settings') or {}).get('n_ctx',data.get('n_ctx'))
                                    reported=data.get('model_path')
                                    if type(actual) is not int or actual!=context or not isinstance(reported,str) or not reported or Path(reported).resolve()!=path:
                                        raise ValueError('Managed server model/context readback mismatch')
                                    if CHILD.poll() is not None: raise ValueError('Managed server exited during startup')
                                    # Prove that the listening socket belongs to our child.
                                    if not owns_listener(port):
                                        raise ValueError('Cannot establish ownership of managed listening socket')
                                    verify_content_identity(identity)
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
