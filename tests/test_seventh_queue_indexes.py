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
        queued=c.execute("EXPLAIN QUERY PLAN "+core.QUEUED_IDS_QUERY).fetchall()
        active=c.execute("EXPLAIN QUERY PLAN "+core.ACTIVE_EXISTS_QUERY).fetchall()
    assert any('queued_jobs_v2' in r[3] for r in queued),[tuple(r) for r in queued]
    assert any('active_jobs_v1' in r[3] for r in active),[tuple(r) for r in active]

def test_partial_indexes_do_not_visit_completed_history(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'queue.db')
    core.init()
    with core.transaction() as c:
        c.executemany('INSERT INTO records VALUES(?,?,?)',[
            ('job',str(i),'{"status":"completed"}') for i in range(5000)])
        c.execute('INSERT INTO records VALUES(?,?,?)',('job','queued','{"status":"queued"}'))
        steps=[]
        c.set_progress_handler(lambda: steps.append(1) or 0,1)
        assert [r[0] for r in c.execute(core.QUEUED_IDS_QUERY)]==['queued']
        assert len(steps)<200
        steps.clear()
        assert c.execute(core.ACTIVE_EXISTS_QUERY).fetchone()[0]==1
        assert len(steps)<200
        c.set_progress_handler(None,0)
