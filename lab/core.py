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

# Guard JSON extraction so legacy malformed records cannot break index creation.
JOB_STATUS_SQL="CASE WHEN json_valid(body) THEN json_extract(body,'$.status') END"
ACTIVE_JOB_SQL="("+JOB_STATUS_SQL+" IN ('queued','running') OR NOT json_valid(body))"
QUEUED_JOB_SQL=JOB_STATUS_SQL+"='queued'"
QUEUED_IDS_QUERY="SELECT id FROM records INDEXED BY queued_jobs_v2 WHERE kind='job' AND "+QUEUED_JOB_SQL+" ORDER BY rowid ASC"
ACTIVE_EXISTS_QUERY="SELECT 1 FROM records INDEXED BY active_jobs_v1 WHERE kind='job' AND "+ACTIVE_JOB_SQL+" LIMIT 1"

def init():
    with transaction() as c:
        c.executescript('''PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS records(kind TEXT,id TEXT,body TEXT,PRIMARY KEY(kind,id));''')
        c.execute("CREATE INDEX IF NOT EXISTS queued_jobs_v2 ON records(id) WHERE kind='job' AND "+QUEUED_JOB_SQL)
        c.execute("DROP INDEX IF EXISTS queue_status_v1")
        c.execute("CREATE INDEX IF NOT EXISTS active_jobs_v1 ON records(id) WHERE kind='job' AND "+ACTIVE_JOB_SQL)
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
def history_records():
    """Read current runs then archived attempts, in legacy order, from one snapshot."""
    with transaction() as c:
        c.execute('BEGIN')
        for kind in ('run','attempt'):
            for row in c.execute('SELECT body FROM records WHERE kind=? ORDER BY rowid DESC',(kind,)):
                yield json.loads(row[0])

def ranking_inputs():
    """Yield completed jobs and their exact run records from one read snapshot.

    Only one job's task payload and run records are materialized at a time.
    Historical attempts and unrelated runs are not loaded for rankings.
    """
    with transaction() as c:
        c.execute('BEGIN')
        jobs=c.execute("SELECT body FROM records WHERE kind='job' AND "+JOB_STATUS_SQL+"='completed' ORDER BY rowid DESC")
        for row in jobs:
            job=json.loads(row[0])
            if not isinstance(job,dict) or not isinstance(job.get('id'),str) or not isinstance(job.get('tasks'),list): continue
            runs=[]
            for start in range(0,len(job['tasks']),500):
                ids=[job['id']+':'+str(i) for i in range(start,min(start+500,len(job['tasks'])))]
                placeholders=','.join('?' for _ in ids)
                for record in c.execute("SELECT body FROM records WHERE kind='run' AND id IN ("+placeholders+")",ids):
                    runs.append(json.loads(record[0]))
            yield job,runs

def queued_job_ids():
    with transaction() as c:
        return [r[0] for r in c.execute(QUEUED_IDS_QUERY)]

def has_active_jobs():
    with transaction() as c:
        # Fail closed if a malformed historical job prevents reliable status.
        return c.execute(ACTIVE_EXISTS_QUERY).fetchone() is not None

def failed_job_tasks(job_id,task_count):
    """Read only completion status for the exact expected run IDs.

    A single read transaction provides a consistent snapshot. Bound the
    number of SQL parameters for SQLite builds with the older 999 limit.
    """
    successes=0
    with transaction() as c:
        c.execute('BEGIN')
        for start in range(0,task_count,500):
            ids=[job_id+':'+str(i) for i in range(start,min(start+500,task_count))]
            placeholders=','.join('?' for _ in ids)
            successes+=c.execute(
                "SELECT count(*) FROM records WHERE kind='run' AND id IN ("+placeholders+") "
                "AND CASE WHEN json_valid(body) THEN json_extract(body,'$.status') END='success'",
                ids).fetchone()[0]
    return task_count-successes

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

NVIDIA_BASE_FIELDS='index,uuid,name,memory.total,memory.free,memory.used,utilization.gpu,temperature.gpu,power.draw'
NVIDIA_CLOCK_FIELDS='clocks.current.graphics,clocks.current.memory,power.limit,clocks_throttle_reasons.active'

def nvidia_query(fields):
    return command(['nvidia-smi','--query-gpu='+fields,'--format=csv,noheader,nounits'])

def apply_nvidia_clocks(g,values):
    for key,value in zip(('graphics_clock_mhz','memory_clock_mhz','power_limit_watts'),values[:3]):
        n=num(value)
        if n is not None and n>=0: g[key]=n
    try:
        mask=int(values[3],16) if values[3].lower().startswith('0x') else None
        if mask is not None and mask>=0:
            g['clock_event_mask']=mask
            g['thermal_throttle_active']=bool(mask & 0x60)
    except ValueError: pass

def nvidia_clock_evidence(gpus):
    """Optional independent query; older drivers retain basic GPU discovery."""
    by_id={g['id']:g for g in gpus if g.get('source')=='nvidia-smi'}
    if not by_id: return
    out=nvidia_query('uuid,'+NVIDIA_CLOCK_FIELDS)
    for line in (out or '').splitlines():
        parts=[x.strip() for x in line.split(',')]
        if len(parts)==5 and parts[0] in by_id: apply_nvidia_clocks(by_id[parts[0]],parts[1:])

def pci_identity(value):
    """Normalize NVIDIA and Linux PCI bus identifiers without guessing device order."""
    import re
    match=re.fullmatch(r'([0-9a-fA-F]{4,8}):([0-9a-fA-F]{2}):([0-9a-fA-F]{2})[.]([0-7])',str(value))
    if not match: return None
    domain,bus,device,function=match.groups()
    return (int(domain,16),int(bus,16),int(device,16),int(function))

def nvidia_gpus():
    out=nvidia_query(NVIDIA_BASE_FIELDS+',pci.bus_id')
    if not out: out=nvidia_query(NVIDIA_BASE_FIELDS)
    return parse_nvidia_gpus(out)

def parse_nvidia_gpus(out,combined=False):
    result=[]
    for line in (out or '').splitlines():
        p=[x.strip() for x in line.split(',')]
        if len(p) not in ((14,) if combined else (9,10)) or not p[1].startswith('GPU-'): continue
        g=dict(index=p[0],id=p[1],name=p[2],total_mib=num(p[3]),free_mib=num(p[4]),used_mib=num(p[5]),utilization=num(p[6]),temperature=num(p[7]),watts=num(p[8]),source='nvidia-smi')
        if len(p)>=10 and pci_identity(p[9]) is not None: g['pci_bus_id']=p[9]
        if combined: apply_nvidia_clocks(g,p[10:14])
        if any(x['id']==g['id'] for x in result): continue
        for k in ('total_mib','free_mib','used_mib','watts'):
            if g[k] is not None and g[k]<0: g[k]=None
        if g['total_mib'] is not None:
            for k in ('free_mib','used_mib'):
                if g[k] is not None and g[k]>g['total_mib']: g[k]=None
        if g['utilization'] is not None and not 0<=g['utilization']<=100: g['utilization']=None
        result.append(g)
    return result

def nvidia_snapshot():
    """One combined query where supported; retain independent legacy queries."""
    out=nvidia_query(NVIDIA_BASE_FIELDS+',pci.bus_id,'+NVIDIA_CLOCK_FIELDS)
    if out:
        lines=[line for line in out.splitlines() if line.strip()]
        gpus=parse_nvidia_gpus(out,combined=True)
        # Reject partial/malformed combined snapshots rather than hiding devices.
        if gpus and len(gpus)==len(lines): return gpus
    gpus=nvidia_gpus()
    nvidia_clock_evidence(gpus)
    return gpus

def gpu_snapshot(include_inventory=True):
    gpus=nvidia_snapshot()
    if platform.system()=='Linux':
        for p in Path('/sys/class/drm').glob('card[0-9]*'):
            if not p.name[4:].isdigit(): continue
            d=p/'device'; vendor=(d/'vendor')
            if not vendor.exists(): continue
            try: v=vendor.read_text().strip()
            except OSError: continue
            if v=='0x10de':
                nvidia=[g for g in gpus if g['source']=='nvidia-smi']
                identity=pci_identity(d.resolve().name)
                if identity is not None and any(pci_identity(g.get('pci_bus_id'))==identity for g in nvidia): continue
                # Without complete PCI evidence, avoid double-counting an ambiguous adapter.
                if nvidia and (identity is None or any(pci_identity(g.get('pci_bus_id')) is None for g in nvidia)): continue
            def read(f):
                try:
                    value=int((d/f).read_text())
                    return value if 0<=value<=2**63-1 else None
                except (OSError,ValueError): return None
            total=read('mem_info_vram_total'); used=read('mem_info_vram_used')
            if total is not None and used is not None and used>total: used=None
            utilization=read('gpu_busy_percent')
            if utilization is not None and utilization>100: utilization=None
            scope=gpu_memory_scope(v,total,gtt_total=read('mem_info_gtt_total'))
            gpus.append(dict(id=str(d.resolve()),name={'0x1002':'AMD','0x8086':'Intel','0x10de':'NVIDIA'}.get(v,v)+' '+p.name,total_mib=total/1048576 if total is not None else None,used_mib=used/1048576 if used is not None else None,free_mib=(total-used)/1048576 if total is not None and used is not None else None,utilization=utilization,source='sysfs',memory_scope=scope,shared_memory=scope=='possibly-shared'))
    elif include_inventory and platform.system()=='Windows':
        out=command(['powershell','-NoProfile','-Command','Get-CimInstance Win32_VideoController | Select-Object Name,PNPDeviceID | ConvertTo-Json -Compress'])
        if out:
            try:
                a=json.loads(out)
                for d in a if isinstance(a,list) else [a]:
                    if not isinstance(d,dict) or not isinstance(d.get('Name'),str) or not isinstance(d.get('PNPDeviceID'),str) or not d['PNPDeviceID']: continue
                    if 'NVIDIA' in d['Name'].upper() and any(g['source']=='nvidia-smi' for g in gpus): continue
                    gpus.append(dict(id=d['PNPDeviceID'],name=d['Name'],total_mib=None,free_mib=None,source='CIM'))
            except (ValueError,KeyError): pass
    return gpus

def hardware_sample():
    """Dynamic telemetry only; static inventory is recorded before inference."""
    vm=psutil.virtual_memory()
    return dict(ram_total=vm.total,ram_free=vm.available,cpu_percent=psutil.cpu_percent(),cpu_frequency_mhz=cpu_frequency_mhz(),gpus=gpu_snapshot(include_inventory=False))

def hardware():
    vm=psutil.virtual_memory(); disk=shutil.disk_usage(ROOT); gpus=gpu_snapshot()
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
    """Commit one validated inventory snapshot and absence evidence together."""
    ids=set()
    for m in result:
        if not isinstance(m,dict) or not isinstance(m.get('id'),str) or not m['id'] or m.get('endpoint')!=ep['id'] or m['id'] in ids:
            raise ValueError('Invalid or duplicate model inventory identity')
        ids.add(m['id'])
    with transaction() as c:
        c.execute('BEGIN IMMEDIATE')
        for m in result:
            c.execute('INSERT OR REPLACE INTO records VALUES(?,?,?)',('model',m['id'],encode_record(m)))
        for row in c.execute("SELECT id,body FROM records WHERE kind='model'").fetchall():
            old=json.loads(row['body'])
            if old.get('endpoint')==ep['id'] and old.get('installed') and row['id'] not in ids:
                old.update(installed=False,inventory_missing=now())
                c.execute("UPDATE records SET body=? WHERE kind='model' AND id=?",(encode_record(old),row['id']))
    return result

def inventory_entries(raw,key):
    if not isinstance(raw,dict) or not isinstance(raw.get(key),list) or any(not isinstance(m,dict) for m in raw[key]):
        raise ValueError('Malformed backend inventory')
    return raw[key]

def fetch(ep,path):
    from .network import backend_request,bounded_json
    deadline=time.monotonic()+20
    with backend_request(ep,'GET',endpoint_url(ep['url'],path),headers=headers(ep),timeout=20,stream=True) as r: return bounded_json(r,deadline=deadline)
def installed(ep,raw=None,persist=True):
    oll=ep['type']=='ollama'
    if raw is None: raw=fetch(ep,'/api/tags' if oll else '/models')
    result=[]; names=set()
    for m in inventory_entries(raw,'models' if oll else 'data'):
        name=m.get('name') if oll else m.get('id'); d=m.get('details') or {}
        if not isinstance(name,str) or not name or name in names or not isinstance(d,dict):
            raise ValueError('Malformed or duplicate backend model')
        names.add(name)
        item=dict(id=ep['id']+':'+name,name=name,digest=m.get('digest'),source=ep['type'],endpoint=ep['id'],size=m.get('size'),parameters=d.get('parameter_size'),architecture=d.get('family'),quantization=d.get('quantization_level'),license=None,verified=now(),installed=True)
        result.append(item)
    return reconcile_inventory(ep,result) if persist else result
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
