from lab import core

def test_queue_projection_preserves_oldest_first(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'queue.db')
    core.init()
    for i in range(100):
        core.put('job',str(i),{'id':str(i),'status':'completed','tasks':['fixture']*100})
    for jid,status in [('a','queued'),('b','running'),('c','queued'),('d','paused')]:
        core.put('job',jid,{'id':jid,'status':status})
    def forbidden(*args,**kwargs): raise AssertionError('Historical payload decoded in Python')
    monkeypatch.setattr(core.json,'loads',forbidden)
    assert core.queued_job_ids()==['a','c']
    assert core.has_active_jobs()

def test_idle_guard_status_and_corrupt_job(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'queue.db')
    core.init()
    for status in ('completed','cancelled','paused','error'):
        core.put('job',status,{'id':status,'status':status})
    assert not core.has_active_jobs()
    assert core.queued_job_ids()==[]
    with core.transaction() as c:
        c.execute('INSERT INTO records VALUES(?,?,?)',('job','broken','{invalid'))
    assert core.has_active_jobs()
    assert core.queued_job_ids()==[]
