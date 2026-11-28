from unittest.mock import patch
import pytest
from lab import core,managed
from lab.network import backend_request

class Reply:
    status_code=302
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def raise_for_status(self): pass

def test_backend_redirect_refused():
    with patch('lab.network.requests.get',return_value=Reply()) as get:
        with pytest.raises(core.requests.HTTPError,match='redirect'):
            with backend_request({'type':'openai'},'GET','http://localhost/v1/models'): pass
        assert get.call_args.kwargs['allow_redirects'] is False

def test_managed_socket_loss(monkeypatch):
    monkeypatch.setattr(managed,'status',lambda:{'running':True})
    monkeypatch.setattr(managed,'STATE',{'status':'ready','generation':'x','port':18081})
    monkeypatch.setattr(managed,'owns_listener',lambda port:False)
    with pytest.raises(ValueError,match='socket ownership'):
        managed.require_owned({'id':managed.ENDPOINT,'managed':True,'generation':'x','url':'http://127.0.0.1:18081/v1'})

def test_managed_root_url_and_port(monkeypatch):
    monkeypatch.setattr(managed,'status',lambda:{'running':True})
    monkeypatch.setattr(managed,'STATE',{'status':'ready','generation':'x','port':18081})
    monkeypatch.setattr(managed,'owns_listener',lambda port:True)
    ep={'id':managed.ENDPOINT,'managed':True,'generation':'x','url':'http://127.0.0.1:18081'}
    managed.require_owned(ep)
    with pytest.raises(ValueError,match='owned loopback port'):
        with backend_request(ep,'GET','http://127.0.0.1:18082/props'): pass
