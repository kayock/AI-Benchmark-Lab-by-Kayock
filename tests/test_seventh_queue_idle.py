import threading
from lab import bench

def test_idle_worker_only_reads_after_signal(monkeypatch):
    stop=threading.Event()
    scans=[]
    class Wake:
        def __init__(self): self.waits=0
        def clear(self): pass
        def wait(self,timeout):
            self.waits+=1
            if self.waits==4: return True
            if self.waits==8: stop.set()
            return False
    wake=Wake()
    monkeypatch.setattr(bench,'WAKE',wake)
    def queued():
        scans.append('job')
        return []
    monkeypatch.setattr(bench,'queued_job_ids',queued)
    def get(*args): raise AssertionError('Historical jobs must not be reloaded')
    monkeypatch.setattr(bench,'get',get)
    bench.run_queue(stop)
    assert scans==['job','job']
    assert wake.waits==8

def test_signal_during_scan_is_not_lost(monkeypatch):
    stop=threading.Event()
    wake=threading.Event()
    scans=[]
    monkeypatch.setattr(bench,'WAKE',wake)
    def queued():
        scans.append('job')
        if len(scans)==1: wake.set()
        else: stop.set()
        return []
    monkeypatch.setattr(bench,'queued_job_ids',queued)
    bench.run_queue(stop)
    assert scans==['job','job']

def test_stale_queued_candidate_rechecked(monkeypatch):
    stop=threading.Event()
    monkeypatch.setattr(bench,'WAKE',threading.Event())
    monkeypatch.setattr(bench,'queued_job_ids',lambda:['j'])
    def get(kind,jid):
        stop.set()
        return {'id':jid,'status':'cancelled'}
    monkeypatch.setattr(bench,'get',get)
    def put(*args): raise AssertionError('Cancelled job restarted')
    monkeypatch.setattr(bench,'put',put)
    bench.run_queue(stop)
