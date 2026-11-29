"""Measure synthetic chunked parsing and cancellation probe overhead in isolation."""
import hashlib
import json
import os
import platform
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

def main():
    with tempfile.TemporaryDirectory() as directory:
        os.environ['LAB_DATA']=directory
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
        from lab import core,network
        core.init()
        core.put('job','fixture',{'id':'fixture','status':'running'})
        event=threading.Event()
        def old_probe():
            return core.get('job','fixture')['status']!='running'
        def new_probe():
            return event.is_set()
        payload=b''.join((json.dumps({'index':i,'text':'x'*96})+'\r\n').encode() for i in range(2000))
        class Response:
            def __init__(self,chunked):
                self.raw=SimpleNamespace(chunked=chunked)
            def iter_content(self,chunk_size):
                for i in range(0,len(payload),chunk_size):
                    yield payload[i:i+chunk_size]
        expected=payload.splitlines()
        def parse(chunked):
            def run():
                result=list(network.bounded_lines(Response(chunked),cancel=new_probe))
                if result!=expected: raise RuntimeError('Stream output parity failure')
                return len(result)
            return run
        def probes(probe):
            def run():
                if any(probe() for _ in range(5000)):
                    raise RuntimeError('Unexpected cancellation')
                return 5000
            return run
        report={'python':platform.python_version(),'platform':platform.platform(),
                'payload_bytes':len(payload),'events':len(expected),'probe_count':5000,
                'payload_sha256':hashlib.sha256(payload).hexdigest(),
                'method':'Three alternating trials; synthetic iter_content chunks and isolated cancellation probes. No sockets, live inference or historical executable comparison.'}
        for name,old,new in [('chunked_parser',parse(False),parse(True)),('cancellation_probe',probes(old_probe),probes(new_probe))]:
            times={'reference':[],'optimized':[]}
            for trial in range(3):
                for key,operation in ([('reference',old),('optimized',new)] if trial%2==0 else [('optimized',new),('reference',old)]):
                    start=time.perf_counter()
                    operation()
                    times[key].append(time.perf_counter()-start)
            report[name]={k:{'trials_seconds':v,'median_seconds':statistics.median(v)} for k,v in times.items()}
        result=json.dumps(report,indent=2,sort_keys=True)
        print(result)
        Path(sys.argv[1]).write_text(result+'\n',encoding='utf-8')

if __name__=='__main__': main()
