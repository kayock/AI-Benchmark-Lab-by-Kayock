from .quantization import filename_quantization
import os, sys, json, time, platform, shutil, subprocess, sqlite3, threading, hashlib, uuid
from pathlib import Path
from datetime import datetime, timezone
import psutil, requests
from contextlib import closing, contextmanager
ROOT=Path(os.environ.get('LAB_DATA',str(Path.home()/'.ai-benchmark-lab')))
ROOT.mkdir(parents=True,exist_ok=True)
DB=ROOT/'lab.sqlite3'
def now(): return datetime.now(timezone.utc).isoformat()
def conn():
    c=sqlite3.connect(DB,timeout=30); c.row_factory=sqlite3.Row; return c
@contextmanager
def transaction():
    with closing(conn()) as c:
        with c:
            yield c

def init():
    with transaction() as c:
        c.executescript('''PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS records(kind TEXT,id TEXT,body TEXT,PRIMARY KEY(kind,id));''')
def encode_record(body):
    """Reject new nonfinite JSON; preserve existing legacy records on disk."""
    return json.dumps(body,allow_nan=False)

def put(kind,id,body):
    with transaction() as c: c.execute('INSERT OR REPLACE INTO records VALUES(?,?,?)',(kind,id,encode_record(body)))
def update_record(kind,id,merge):
    """Serialize read-modify-write so concurrent catalog updates cannot be lost."""
    with transaction() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute('SELECT body FROM records WHERE kind=? AND id=?',(kind,id)).fetchone()
        current=json.loads(row[0]) if row else None
        updated=merge(current)
        c.execute('INSERT OR REPLACE INTO records VALUES(?,?,?)',(kind,id,encode_record(updated)))
        return updated

def archive_failed_run(id):
    """Move a failed result into history exactly once, in one transaction."""
    with transaction() as c:
        c.execute('BEGIN IMMEDIATE')
        row=c.execute("SELECT body FROM records WHERE kind='run' AND id=?",(id,)).fetchone()
        if not row: return False
        body=json.loads(row[0])
        if body.get('status')=='success': return False
        aid=id+':attempt:'+str(uuid.uuid4())
        body.update(id=aid,original_run_id=id)
        c.execute('INSERT INTO records VALUES(?,?,?)',('attempt',aid,json.dumps(body)))
        c.execute("DELETE FROM records WHERE kind='run' AND id=?",(id,))
        return True
def get(kind,id):
    with transaction() as c: r=c.execute('SELECT body FROM records WHERE kind=? AND id=?',(kind,id)).fetchone()
    return json.loads(r[0]) if r else None
def rows(kind):
    with transaction() as c: return [json.loads(r[0]) for r in c.execute('SELECT body FROM records WHERE kind=? ORDER BY rowid DESC',(kind,))]
def command(args):
    try: return subprocess.run(args,capture_output=True,text=True,timeout=8,check=True).stdout.strip()
    except (OSError,subprocess.SubprocessError): return None
def num(s):
    try:
        import math
        value=float(s.strip())
        return value if math.isfinite(value) else None
    except (ValueError,AttributeError): return None
def gpu_memory_scope(vendor,vram_total,visible_vram=None,gtt_total=None):
    # AMD APUs often expose a small reserved VRAM aperture plus shared GTT.
    # That pattern is not proof of an APU; exclude ambiguous capacity rather
    # than double-count it as both host RAM and dedicated memory.
    if vendor=='0x1002' and type(vram_total) is int and 0<vram_total<=512*2**20 and type(gtt_total) is int and gtt_total>vram_total:
        return 'possibly-shared'
    if type(vram_total) is int and vram_total>0:
        return 'reported-vram'
    return 'unknown'

def cpu_frequency_mhz():
    try:
        freq=psutil.cpu_freq()
        value=freq.current if freq else None
        return num(str(value)) if value is not None and value>0 else None
    except (OSError,ValueError,NotImplementedError,AttributeError):
        return None

def nvidia_clock_evidence(gpus):
    """Optional independent query; older drivers retain basic GPU discovery."""
    if not gpus: return
    out=command(['nvidia-smi','--query-gpu=uuid,clocks.current.graphics,clocks.current.memory,power.limit,clocks_throttle_reasons.active','--format=csv,noheader,nounits'])
    if not out: return
    by_id={g['id']:g for g in gpus if g.get('source')=='nvidia-smi'}
    for line in out.splitlines():
        parts=[x.strip() for x in line.split(',')]
        if len(parts)!=5 or parts[0] not in by_id: continue
        g=by_id[parts[0]]
        for key,value in zip(('graphics_clock_mhz','memory_clock_mhz','power_limit_watts'),parts[1:4]):
            n=num(value)
            if n is not None and n>=0: g[key]=n
        try:
            mask=int(parts[4],16) if parts[4].lower().startswith('0x') else None
            if mask is not None and mask>=0:
                g['clock_event_mask']=mask
                # NVIDIA SW thermal slowdown (0x20), HW thermal slowdown (0x40).
                g['thermal_throttle_active']=bool(mask & 0x60)
        except ValueError: pass

def pci_identity(value):
    """Normalize NVIDIA and Linux PCI bus identifiers without guessing device order."""
    import re
    match=re.search(r'([0-9a-fA-F]{4,8}):([0-9a-fA-F]{2}):([0-9a-fA-F]{2})\.([0-7])
    vm=psutil.virtual_memory(); disk=shutil.disk_usage(ROOT); gpus=nvidia_gpus()
    nvidia_clock_evidence(gpus)
    if platform.system()=='Linux':
        for p in Path('/sys/class/drm').glob('card[0-9]*'):
            if not p.name[4:].isdigit(): continue
            d=p/'device'; vendor=(d/'vendor')
            if not vendor.exists(): continue
            try: v=vendor.read_text().strip()
            except OSError: continue
            if v=='0x10de':
                pci=pci_identity(d.resolve().name)
                if pci is not None and any(pci_identity(g.get('pci_bus_id'))==pci for g in gpus if g.get('source')=='nvidia-smi'): continue
                # Older query without PCI evidence: avoid double-counting capacity.
                if any(g.get('source')=='nvidia-smi' and not g.get('pci_bus_id') for g in gpus): continue
            def read(f):
                try: return int((d/f).read_text())
                except (OSError,ValueError): return None
            total=read('mem_info_vram_total'); used=read('mem_info_vram_used')
            scope=gpu_memory_scope(v,total,gtt_total=read('mem_info_gtt_total'))
            gpus.append(dict(id=str(d.resolve()),name={'0x1002':'AMD','0x8086':'Intel','0x10de':'NVIDIA'}.get(v,v)+' '+p.name,total_mib=total/1048576 if total is not None else None,used_mib=used/1048576 if used is not None else None,free_mib=(total-used)/1048576 if total is not None and used is not None else None,utilization=read('gpu_busy_percent'),source='sysfs',memory_scope=scope,shared_memory=scope=='possibly-shared'))
    elif platform.system()=='Windows':
        out=command(['powershell','-NoProfile','-Command','Get-CimInstance Win32_VideoController | Select-Object Name,PNPDeviceID | ConvertTo-Json -Compress'])
        if out:
            try:
                a=json.loads(out)
                for d in a if isinstance(a,list) else [a]:
                    if not isinstance(d,dict) or not isinstance(d.get('Name'),str) or not isinstance(d.get('PNPDeviceID'),str): continue
                    if 'NVIDIA' in d['Name'].upper() and gpus: continue
                    gpus.append(dict(id=d['PNPDeviceID'],name=d['Name'],total_mib=None,free_mib=None,source='CIM'))
            except (ValueError,KeyError): pass
    cpu=platform.processor()
    if sys.platform.startswith('linux'):
        try: cpu=next(x.split(':',1)[1].strip() for x in Path('/proc/cpuinfo').read_text().splitlines() if x.startswith('model name'))
        except (OSError,StopIteration): pass
    h=dict(cpu=cpu or platform.machine(),architecture=platform.machine(),cores=psutil.cpu_count(logical=False),threads=psutil.cpu_count(),ram_total=vm.total,ram_free=vm.available,cpu_percent=psutil.cpu_percent(),cpu_frequency_mhz=cpu_frequency_mhz(),storage_total=disk.total,storage_free=disk.free,storage_path=str(ROOT),gpus=gpus,capabilities={'CPU':True,'CUDA':True if any(g['source']=='nvidia-smi' for g in gpus) else None,'ROCm':bool(shutil.which('rocminfo')),'Vulkan':bool(shutil.which('vulkaninfo'))},runtime_executables={x:shutil.which(x) for x in ['ollama','llama-server','lms']},timestamp=now())
    return h
def fingerprint(obj): return hashlib.sha256(json.dumps(obj,sort_keys=True).encode()).hexdigest()
def endpoint_url(base,path): return base.rstrip('/')+path
def valid_key_env(name):
    import re
    return isinstance(name,str) and (name=='LAB_UNUSED_KEY' or bool(re.fullmatch(r'LAB_API_KEY_[A-Z0-9_]{1,64}',name)))
def headers(ep):
    name=ep.get('key_env','LAB_UNUSED_KEY')
    if not valid_key_env(name): raise ValueError('Use an explicitly configured LAB_API_KEY_* variable')
    key=os.environ.get(name,'') if name!='LAB_UNUSED_KEY' else ''
    return {'Authorization':'Bearer '+key} if key else {}
def reconcile_inventory(ep,result):
    ids={m['id'] for m in result}
    for m in rows('model'):
        if m.get('endpoint')==ep['id'] and m.get('installed') and m['id'] not in ids:
            put('model',m['id'],{**m,'installed':False,'inventory_missing':now()})
    return result
def fetch(ep,path):
    from .network import backend_request,bounded_json
    deadline=time.monotonic()+20
    with backend_request(ep,'GET',endpoint_url(ep['url'],path),headers=headers(ep),timeout=20,stream=True) as r: return bounded_json(r,deadline=deadline)
def installed(ep):
    oll=ep['type']=='ollama'; raw=fetch(ep,'/api/tags' if oll else '/models'); result=[]
    for m in raw.get('models' if oll else 'data',[]):
        name=m.get('name') if oll else m.get('id'); d=m.get('details',{})
        if not name: continue
        item=dict(id=ep['id']+':'+name,name=name,digest=m.get('digest'),source=ep['type'],endpoint=ep['id'],size=m.get('size'),parameters=d.get('parameter_size'),architecture=d.get('family'),quantization=d.get('quantization_level'),license=None,verified=now(),installed=True)
        put('model',item['id'],item); result.append(item)
    return result
def discover(q):
    """Compatibility entry point using the revision-pinned catalog transport."""
    from .upgrade import discover_v2
    return discover_v2(q)

TASKS={'conversation','assistant','coding','math','science','creative','tools','agent','context','speed','intelligence'}
def recommend(m,h,context=4096,kv_mib=512):
    """Legacy 0.1 estimator retained for regression compatibility; API uses upgrade.estimate."""
    size=m.get('size'); free=[g['free_mib']*1048576 for g in h['gpus'] if g.get('free_mib') is not None]; ram=h['ram_free']; overhead=kv_mib*1048576+512*1048576; need=(size*1.1+overhead) if size else None
    if not need or m.get('sharded'): label='Compatibility unknown'
    elif any(x>=need for x in free): label='Full GPU compatible'
    elif sum(free)>=need and len(free)>1: label='Multi-GPU compatible'
    elif free and ram+sum(free)>=need and ram>=overhead: label='Hybrid CPU/GPU compatible'
    elif ram>=need: label='CPU compatible'
    elif any(g.get('free_mib') is None for g in h['gpus']): label='Compatibility unknown'
    else: label='Insufficient resources'
    return dict(model=m,classification=label,estimated_bytes=need,context=context,evidence={'weight_bytes':size,'per_gpu_free_bytes':free,'ram_free_bytes':ram,'assumed_overhead_bytes':overhead},note='Capacity estimate only; runtime, tensor splits, architecture and actual KV allocation must be verified.')
,str(value))
    if not match: return None
    domain,bus,device,function=match.groups()
    return (int(domain,16),int(bus,16),int(device,16),int(function))

def nvidia_gpus():
    fields='index,uuid,name,memory.total,memory.free,memory.used,utilization.gpu,temperature.gpu,power.draw'
    base=['nvidia-smi','--query-gpu='+fields+',pci.bus_id','--format=csv,noheader,nounits']
    out=command(base)
    if not out: out=command(['nvidia-smi','--query-gpu='+fields,'--format=csv,noheader,nounits'])
    result=[]
    for line in (out or '').splitlines():
        p=[x.strip() for x in line.split(',')]
        if len(p) not in (9,10) or not p[1].startswith('GPU-'): continue
        g=dict(index=p[0],id=p[1],name=p[2],total_mib=num(p[3]),free_mib=num(p[4]),used_mib=num(p[5]),utilization=num(p[6]),temperature=num(p[7]),watts=num(p[8]),source='nvidia-smi')
        if len(p)==10 and pci_identity(p[9]) is not None: g['pci_bus_id']=p[9]
        result.append(g)
    return result

def hardware():
    vm=psutil.virtual_memory(); disk=shutil.disk_usage(ROOT); gpus=[]
    out=command(['nvidia-smi','--query-gpu=index,uuid,name,memory.total,memory.free,memory.used,utilization.gpu,temperature.gpu,power.draw','--format=csv,noheader,nounits'])
    if out:
        for line in out.splitlines():
            p=[x.strip() for x in line.split(',')]
            if len(p)!=9: continue
            gpus.append(dict(index=p[0],id=p[1],name=p[2],total_mib=num(p[3]),free_mib=num(p[4]),used_mib=num(p[5]),utilization=num(p[6]),temperature=num(p[7]),watts=num(p[8]),source='nvidia-smi'))
    nvidia_clock_evidence(gpus)
    if platform.system()=='Linux':
        for p in Path('/sys/class/drm').glob('card[0-9]*'):
            if not p.name[4:].isdigit(): continue
            d=p/'device'; vendor=(d/'vendor')
            if not vendor.exists(): continue
            try: v=vendor.read_text().strip()
            except OSError: continue
            if v=='0x10de' and any(g['source']=='nvidia-smi' for g in gpus): continue
            def read(f):
                try: return int((d/f).read_text())
                except (OSError,ValueError): return None
            total=read('mem_info_vram_total'); used=read('mem_info_vram_used')
            scope=gpu_memory_scope(v,total,gtt_total=read('mem_info_gtt_total'))
            gpus.append(dict(id=str(d.resolve()),name={'0x1002':'AMD','0x8086':'Intel','0x10de':'NVIDIA'}.get(v,v)+' '+p.name,total_mib=total/1048576 if total is not None else None,used_mib=used/1048576 if used is not None else None,free_mib=(total-used)/1048576 if total is not None and used is not None else None,utilization=read('gpu_busy_percent'),source='sysfs',memory_scope=scope,shared_memory=scope=='possibly-shared'))
    elif platform.system()=='Windows':
        out=command(['powershell','-NoProfile','-Command','Get-CimInstance Win32_VideoController | Select-Object Name,PNPDeviceID | ConvertTo-Json -Compress'])
        if out:
            try:
                a=json.loads(out)
                for d in a if isinstance(a,list) else [a]:
                    if 'NVIDIA' in d['Name'].upper() and gpus: continue
                    gpus.append(dict(id=d['PNPDeviceID'],name=d['Name'],total_mib=None,free_mib=None,source='CIM'))
            except (ValueError,KeyError): pass
    cpu=platform.processor()
    if sys.platform.startswith('linux'):
        try: cpu=next(x.split(':',1)[1].strip() for x in Path('/proc/cpuinfo').read_text().splitlines() if x.startswith('model name'))
        except (OSError,StopIteration): pass
    h=dict(cpu=cpu or platform.machine(),architecture=platform.machine(),cores=psutil.cpu_count(logical=False),threads=psutil.cpu_count(),ram_total=vm.total,ram_free=vm.available,cpu_percent=psutil.cpu_percent(),cpu_frequency_mhz=cpu_frequency_mhz(),storage_total=disk.total,storage_free=disk.free,storage_path=str(ROOT),gpus=gpus,capabilities={'CPU':True,'CUDA':True if any(g['source']=='nvidia-smi' for g in gpus) else None,'ROCm':bool(shutil.which('rocminfo')),'Vulkan':bool(shutil.which('vulkaninfo'))},runtime_executables={x:shutil.which(x) for x in ['ollama','llama-server','lms']},timestamp=now())
    return h
def fingerprint(obj): return hashlib.sha256(json.dumps(obj,sort_keys=True).encode()).hexdigest()
def endpoint_url(base,path): return base.rstrip('/')+path
def valid_key_env(name):
    import re
    return isinstance(name,str) and (name=='LAB_UNUSED_KEY' or bool(re.fullmatch(r'LAB_API_KEY_[A-Z0-9_]{1,64}',name)))
def headers(ep):
    name=ep.get('key_env','LAB_UNUSED_KEY')
    if not valid_key_env(name): raise ValueError('Use an explicitly configured LAB_API_KEY_* variable')
    key=os.environ.get(name,'') if name!='LAB_UNUSED_KEY' else ''
    return {'Authorization':'Bearer '+key} if key else {}
def reconcile_inventory(ep,result):
    ids={m['id'] for m in result}
    for m in rows('model'):
        if m.get('endpoint')==ep['id'] and m.get('installed') and m['id'] not in ids:
            put('model',m['id'],{**m,'installed':False,'inventory_missing':now()})
    return result
def fetch(ep,path):
    from .network import backend_request,bounded_json
    deadline=time.monotonic()+20
    with backend_request(ep,'GET',endpoint_url(ep['url'],path),headers=headers(ep),timeout=20,stream=True) as r: return bounded_json(r,deadline=deadline)
def installed(ep):
    oll=ep['type']=='ollama'; raw=fetch(ep,'/api/tags' if oll else '/models'); result=[]
    for m in raw.get('models' if oll else 'data',[]):
        name=m.get('name') if oll else m.get('id'); d=m.get('details',{})
        if not name: continue
        item=dict(id=ep['id']+':'+name,name=name,digest=m.get('digest'),source=ep['type'],endpoint=ep['id'],size=m.get('size'),parameters=d.get('parameter_size'),architecture=d.get('family'),quantization=d.get('quantization_level'),license=None,verified=now(),installed=True)
        put('model',item['id'],item); result.append(item)
    return result
def discover(q):
    """Compatibility entry point using the revision-pinned catalog transport."""
    from .upgrade import discover_v2
    return discover_v2(q)

TASKS={'conversation','assistant','coding','math','science','creative','tools','agent','context','speed','intelligence'}
def recommend(m,h,context=4096,kv_mib=512):
    """Legacy 0.1 estimator retained for regression compatibility; API uses upgrade.estimate."""
    size=m.get('size'); free=[g['free_mib']*1048576 for g in h['gpus'] if g.get('free_mib') is not None]; ram=h['ram_free']; overhead=kv_mib*1048576+512*1048576; need=(size*1.1+overhead) if size else None
    if not need or m.get('sharded'): label='Compatibility unknown'
    elif any(x>=need for x in free): label='Full GPU compatible'
    elif sum(free)>=need and len(free)>1: label='Multi-GPU compatible'
    elif free and ram+sum(free)>=need and ram>=overhead: label='Hybrid CPU/GPU compatible'
    elif ram>=need: label='CPU compatible'
    elif any(g.get('free_mib') is None for g in h['gpus']): label='Compatibility unknown'
    else: label='Insufficient resources'
    return dict(model=m,classification=label,estimated_bytes=need,context=context,evidence={'weight_bytes':size,'per_gpu_free_bytes':free,'ram_free_bytes':ram,'assumed_overhead_bytes':overhead},note='Capacity estimate only; runtime, tensor splits, architecture and actual KV allocation must be verified.')
