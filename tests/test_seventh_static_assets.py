from fastapi.testclient import TestClient
from lab.app import app,STATIC_DIR
from lab import core

def test_dashboard_assets_are_explicit_and_local_only(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'ROOT',tmp_path)
    monkeypatch.setattr(core,'DB',tmp_path/'lab.sqlite3')
    with TestClient(app,base_url='http://127.0.0.1') as client:
        page=client.get('/')
        assert page.status_code==200
        assert 'href="/static/dashboard.css"' in page.text
        assert 'src="/static/dashboard.js"' in page.text
        for name,media in [('dashboard.css','text/css'),('dashboard.js','text/javascript')]:
            response=client.get('/static/'+name)
            assert response.status_code==200
            assert response.headers['content-type'].startswith(media)
            assert response.headers['cache-control']=='no-cache'
            assert response.content==(STATIC_DIR/name).read_bytes()
            assert client.get('/static/'+name,headers={'host':'external.example'}).status_code==403
        assert client.get('/static/unknown').status_code==404
