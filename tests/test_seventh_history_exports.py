import importlib
import asyncio
import json
from pathlib import Path
import pytest
from lab import core, rankings
api=importlib.import_module('lab.app')

def test_history_export_preserves_order_and_contents(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'history.db')
    core.init()
    for kind,id in [('attempt','a'),('run','r1'),('run','r2'),('attempt','b')]:
        core.put(kind,id,{'id':id,'response':'=formula','prompt':'café'})
    expected=core.rows('run')+core.rows('attempt')
    for encoder,media,name,content in [
        (rankings.json_chunks,'application/json','results.json',json.dumps(expected,ensure_ascii=False)),
        (rankings.csv_chunks,'text/csv','results.csv',rankings.csv_runs(expected))]:
        response=api.history_export(encoder,media,name)
        path=Path(response.path)
        try:
            assert path.read_bytes()==content.encode('utf-8')
            assert 'attachment' in response.headers['content-disposition']
            messages=[]
            async def send(message): messages.append(message)
            async def receive():
                await asyncio.Event().wait()
            asyncio.run(response({'type':'http','asgi':{'version':'3.0','spec_version':'2.4'},'method':'GET','headers':[],
                                  'extensions':{'http.response.pathsend':{}}},receive,send))
            assert b''.join(m.get('body',b'') for m in messages)==content.encode('utf-8')
            assert response.headers['cache-control']=='no-store'
            assert not path.exists()
        finally: path.unlink(missing_ok=True)

def test_export_encoder_failure_removes_partial_file(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'history.db')
    monkeypatch.setattr(api.tempfile,'tempdir',str(tmp_path))
    core.init()
    def broken(records):
        yield '['
        raise ValueError('fixture failure')
    with pytest.raises(ValueError,match='fixture failure'):
        api.history_export(broken,'application/json','results.json')
    assert not list(tmp_path.glob('lab-export-*'))

def test_history_snapshot_preserves_archived_attempts(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'history.db')
    core.init()
    core.put('run','r',{'id':'r'})
    core.put('attempt','a',{'id':'a','score':1})
    records=core.history_records()
    try:
        assert next(records)['id']=='r'
        core.put('attempt','a',{'id':'a','score':0})
        assert next(records)['score']==1
    finally: records.close()

@pytest.mark.parametrize('failure',[OSError,asyncio.CancelledError])
def test_export_send_failure_removes_file(tmp_path,monkeypatch,failure):
    monkeypatch.setattr(core,'DB',tmp_path/'history.db')
    core.init()
    core.put('run','r',{'id':'r'})
    response=api.history_export(rankings.json_chunks,'application/json','results.json')
    path=Path(response.path)
    attempted=[]
    async def send(message):
        if message['type']=='http.response.body':
            attempted.append(True)
            raise failure('interrupted send')
    async def receive():
        await asyncio.Event().wait()
    try:
        try:
            asyncio.run(response({'type':'http','asgi':{'version':'3.0','spec_version':'2.4'},'method':'GET','headers':[],
                                  'extensions':{}},receive,send))
        except (OSError,asyncio.CancelledError):
            pass
        assert attempted, 'Fixture must reach the interrupted body send'
        assert not path.exists()
    finally: path.unlink(missing_ok=True)
