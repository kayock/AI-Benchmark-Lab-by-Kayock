"""Launch the installed application using its actual platform startup script."""
import json
import os
import socket
import sqlite3
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
installer=['cmd.exe','/d','/c','install.bat'] if os.name=='nt' else ['sh','install.sh']
marker=ROOT/'.venv/.lab-install-complete'
before=marker.read_bytes()
expected=os.environ.get('LAB_EXPECT_PYTHON')
actual='.'.join(map(str,json.loads(before)['python'][:2]))
if expected and actual!=expected:
    raise RuntimeError(f'Installer Python mismatch: expected {expected}, got {actual}')
print('Installed Python version:',actual)
subprocess.run(installer,cwd=ROOT,check=True,timeout=60)
assert marker.read_bytes()==before
print('Existing environment verification passed without marker replacement')
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
with tempfile.TemporaryDirectory() as data:
    # Seed a disposable database using the original records-only schema.
    # No application imports or real endpoints are needed to create it.
    db=Path(data)/'lab.sqlite3'
    original={
        ('endpoint','legacy'): {'id':'legacy','type':'openai','url':'http://127.0.0.1:1/v1'},
        ('job','completed'): {'id':'completed','status':'completed','tasks':[],'version':'0.1.0'},
        ('job','interrupted'): {'id':'interrupted','status':'running','tasks':[],'epoch':4},
        ('run','completed:0'): {'id':'completed:0','job':'completed','status':'success','response':'legacy result','version':'0.1.0'},
        ('attempt','old-attempt'): {'id':'old-attempt','status':'error','response':'historical attempt'},
        ('model','legacy-model'): {'id':'legacy-model','source':'fixture','name':'Legacy model'}
    }
    with sqlite3.connect(db) as c:
        c.execute('CREATE TABLE records(kind TEXT,id TEXT,body TEXT,PRIMARY KEY(kind,id))')
        c.executemany('INSERT INTO records VALUES(?,?,?)',[(kind,id,json.dumps(body)) for (kind,id),body in original.items()])
    c.close()
    backup=Path(data)/'pre-upgrade.sqlite3'
    shutil.copyfile(db,backup)
    env={**os.environ,'LAB_DATA':data,'LAB_PORT':str(port)}
    windows=os.name=='nt'
    args=['cmd.exe','/d','/c','start.bat'] if windows else ['sh','start.sh']
    proc=subprocess.Popen(args,cwd=ROOT,env=env,creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if windows else 0)
    try:
        for _ in range(150):
            if proc.poll() is not None: raise RuntimeError('Installed application exited')
            try:
                with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/version',timeout=1) as r:
                    assert json.load(r)['version']==(ROOT/'VERSION').read_text().strip()
                break
            except OSError: time.sleep(.2)
        else: raise RuntimeError('Installed application did not become ready')
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/diagnostics',timeout=5) as r:
            counts=json.load(r)['database_counts']
            assert counts['endpoint']==1 and counts['job']==2 and counts['run']==1 and counts['attempt']==1 and counts['model']==1
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/jobs',timeout=5) as r:
            jobs={j['id']:j for j in json.load(r)}
            assert jobs['completed']==original['job','completed']
            assert jobs['interrupted']['status']=='paused' and jobs['interrupted']['epoch']==4
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/export.json',timeout=5) as r:
            assert json.load(r)==[original['run','completed:0'],original['attempt','old-attempt']]
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/endpoints',timeout=5) as r:
            assert json.load(r)==[original['endpoint','legacy']]
        for asset,media_type in [('dashboard.css','text/css'),('dashboard.js','text/javascript')]:
            with urllib.request.urlopen(f'http://127.0.0.1:{port}/static/{asset}',timeout=5) as r:
                assert r.headers.get_content_type()==media_type
                assert r.read()==(ROOT/'static'/asset).read_bytes()
        print('Installed application startup, diagnostics and dashboard assets passed')
        stop=['cmd.exe','/d','/c','stop.bat'] if windows else ['sh','stop.sh']
        subprocess.run(stop,cwd=ROOT,env=env,check=True,timeout=15)
        assert proc.wait(timeout=30)==0
        print('Cooperative standalone shutdown passed')
        with sqlite3.connect(db) as c:
            stored={(kind,id):json.loads(body) for kind,id,body in c.execute('SELECT kind,id,body FROM records')}
        c.close()
        for key,value in original.items():
            if key!=('job','interrupted'): assert stored[key]==value
        assert stored['job','interrupted']['status']=='paused'
        # Exercise the documented stopped-server database restore on the
        # disposable fixture, including removing migrated WAL sidecars.
        for suffix in ('-wal','-shm'):
            Path(str(db)+suffix).unlink(missing_ok=True)
        shutil.copyfile(backup,db)
        with sqlite3.connect(db) as c:
            restored={(kind,id):json.loads(body) for kind,id,body in c.execute('SELECT kind,id,body FROM records')}
        c.close()
        assert restored==original
        print('Legacy schema upgrade, historical record preservation and stopped-server backup restore passed')
    finally:
        if proc.poll() is None:
            if windows:
                import signal
                proc.send_signal(signal.CTRL_BREAK_EVENT)
            else: proc.terminate()
        try: proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            if windows: subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],check=False)
            else: proc.kill()
            proc.wait(timeout=10)
