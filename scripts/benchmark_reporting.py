"""Reproducible synthetic reporting comparison; never use the user's database."""
import hashlib
import json
import platform
import statistics
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

def measure(operation):
    tracemalloc.start()
    start=time.perf_counter()
    try:
        result=operation()
        elapsed=time.perf_counter()-start
        _,peak=tracemalloc.get_traced_memory()
        return result,{'seconds':elapsed,'python_peak_bytes':peak}
    finally:
        tracemalloc.stop()

def main():
    with tempfile.TemporaryDirectory() as directory:
        import os
        os.environ['LAB_DATA']=directory
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        from lab import core,rankings
        core.init()
        # Every completed job has two comparable observational runs.
        jobs=100
        unrelated=400
        payload='x'*16384
        with core.transaction() as c:
            for n in range(jobs):
                jid='job-'+str(n)
                task={'endpoint':'ep','model':'fixture','settings':{},'case':['math','2+2','4']}
                job={'id':jid,'status':'completed','tasks':[task,task]}
                c.execute('INSERT INTO records VALUES(?,?,?)',('job',jid,core.encode_record(job)))
                for i in range(2):
                    rid=jid+':'+str(i)
                    run={'id':rid,'status':'success','verification':'verified','category':'math','score':1,
                         'runtime':{'backend':'fixture','applied':{}},'hardware':{'cpu':'fixture','gpus':[]},
                         'response':payload,'generation_tps':10,'ttft_s':0.1}
                    c.execute('INSERT INTO records VALUES(?,?,?)',('run',rid,core.encode_record(run)))
            for i in range(unrelated):
                rid='unrelated-'+str(i)
                c.execute('INSERT INTO records VALUES(?,?,?)',('run',rid,core.encode_record({'id':rid,'response':payload})))
        def old_rank():
            return rankings.leaderboard_data(core.rows('job'),core.rows('run'))
        def new_rank():
            return rankings.stored_leaderboard()
        def old_export():
            data=json.dumps(core.rows('run')+core.rows('attempt'),ensure_ascii=False).encode('utf-8')
            return hashlib.sha256(data).hexdigest()
        def new_export():
            digest=hashlib.sha256()
            with (Path(directory)/'report.json').open('wb') as f:
                from contextlib import closing
                with closing(core.history_records()) as records:
                    for chunk in rankings.json_chunks(records):
                        f.write(chunk.encode('utf-8'))
            with (Path(directory)/'report.json').open('rb') as f:
                for block in iter(lambda:f.read(65536),b''): digest.update(block)
            return digest.hexdigest()
        report={'python':platform.python_version(),'platform':platform.platform(),
                'jobs':jobs,'runs':jobs*2+unrelated,'payload_chars':len(payload),
                'method':'Three alternating trials; tracemalloc Python allocations, not process RSS; synthetic records; excludes HTTP transfer.'}
        for name,old,new in [('ranking',old_rank,new_rank),('json_export',old_export,new_export)]:
            measurements={'old':[],'new':[]}
            for trial in range(3):
                outcomes={}
                for label,operation in ([('old',old),('new',new)] if trial%2==0 else [('new',new),('old',old)]):
                    outcomes[label],sample=measure(operation)
                    measurements[label].append(sample)
                if outcomes['old']!=outcomes['new']: raise RuntimeError(name+' parity failure')
                if name=='ranking' and len(outcomes['old'])!=jobs: raise RuntimeError('Unexpected ranking count')
            report[name]={k:{'trials':v,'median_seconds':statistics.median(x['seconds'] for x in v),
                             'median_python_peak_bytes':statistics.median(x['python_peak_bytes'] for x in v)}
                          for k,v in measurements.items()}
        result=json.dumps(report,indent=2,sort_keys=True)
        print(result)
        Path(sys.argv[1]).write_text(result+'\n',encoding='utf-8')

if __name__=='__main__': main()
