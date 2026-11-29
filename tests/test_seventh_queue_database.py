from contextlib import closing
from lab import core

def test_completion_uses_one_connection_and_exact_run_ids(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'lab.sqlite3')
    core.init()
    with core.transaction() as c:
        records=[('run',f'job:{i}',core.encode_record({'status':'success','response':'x'*1024})) for i in range(1200) if i!=17]
        records.extend([('run','job:17:attempt:old','{"status":"success"}'),
                        ('attempt','job:17','{"status":"success"}'),
                        ('run','job-other:17','{"status":"success"}'),
                        ('run','job:1200','{"status":"success"}')])
        c.executemany('INSERT INTO records VALUES(?,?,?)',records)
        c.execute("UPDATE records SET body=? WHERE kind='run' AND id='job:501'",('{"status":"error"}',))
        c.execute("UPDATE records SET body=? WHERE kind='run' AND id='job:999'",('invalid legacy json',))
    connections=[]
    statements=[]
    original=core.conn
    def tracked():
        c=original()
        connections.append(c)
        c.set_trace_callback(statements.append)
        return c
    monkeypatch.setattr(core,'conn',tracked)
    assert core.failed_job_tasks('job',1200)==3
    assert len(connections)==1
    assert len([s for s in statements if s.startswith('SELECT count(*)')])==3

def test_completion_empty_and_missing_jobs(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'lab.sqlite3')
    core.init()
    assert core.failed_job_tasks('empty',0)==0
    assert core.failed_job_tasks('missing',3)==3

def test_completion_refuses_non_success_records(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'lab.sqlite3')
    core.init()
    for i,status in enumerate(['success','error','interrupted',None,True]):
        core.put('run',f'j:{i}',{'status':status})
    assert core.failed_job_tasks('j',5)==4
