from lab import core

def test_upgrade_indexes_preserve_legacy_records(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'legacy.db')
    with core.transaction() as c:
        c.execute('CREATE TABLE records(kind TEXT,id TEXT,body TEXT,PRIMARY KEY(kind,id))')
        c.executemany('INSERT INTO records VALUES(?,?,?)',[
            ('job','old','{"status":"completed"}'),
            ('job','broken','{invalid'),
            ('job','first','{"status":"queued"}'),
            ('job','second','{"status":"queued"}')])
        before=[tuple(r) for r in c.execute('SELECT rowid,* FROM records ORDER BY rowid')]
    core.init()
    core.init()
    with core.transaction() as c:
        after=[tuple(r) for r in c.execute('SELECT rowid,* FROM records ORDER BY rowid')]
    assert before==after
    assert core.queued_job_ids()==['first','second']
    assert core.has_active_jobs()

def test_indexes_follow_job_transitions(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'queue.db')
    core.init()
    for i in range(200):
        core.put('job',str(i),{'status':'completed','tasks':['fixture']*100})
    core.put('job','a',{'status':'queued'})
    core.put('job','b',{'status':'queued'})
    assert core.queued_job_ids()==['a','b']
    assert core.has_active_jobs()
    core.put('job','a',{'status':'running'})
    core.put('job','b',{'status':'cancelled'})
    assert core.queued_job_ids()==[]
    assert core.has_active_jobs()
    core.put('job','a',{'status':'completed'})
    assert not core.has_active_jobs()
    core.put('job','b',{'status':'queued'})
    assert core.queued_job_ids()==['b']

def test_queue_query_plans_use_indexes(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'queue.db')
    core.init()
    with core.transaction() as c:
        c.executemany('INSERT INTO records VALUES(?,?,?)',[
            ('job',str(i),'{"status":"completed"}') for i in range(1000)])
        c.execute('ANALYZE')
        queued=c.execute("EXPLAIN QUERY PLAN SELECT id FROM records WHERE kind='job' AND "+core.JOB_STATUS_SQL+"='queued' ORDER BY rowid ASC").fetchall()
        active=c.execute("EXPLAIN QUERY PLAN SELECT 1 FROM records WHERE kind='job' AND "+core.ACTIVE_JOB_SQL+" LIMIT 1").fetchall()
    assert any('queue_status_v1' in r[3] for r in queued)
    assert any('active_jobs_v1' in r[3] or 'queue_status_v1' in r[3] for r in active)
