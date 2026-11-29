from unittest.mock import patch
import pytest
from lab import core,adapters

@pytest.fixture
def db(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'lab.sqlite3')
    core.init()
    return {'id':'fixture','type':'openai','backend':'llamacpp','url':'http://localhost:8080/v1'}

def test_malformed_inventory_keeps_prior_records(db):
    old={'id':'fixture:old','name':'old','endpoint':'fixture','installed':True}
    core.put('model',old['id'],old)
    with patch('lab.adapters.fetch',return_value={'data':[{'id':'new'},None]}):
        with pytest.raises(ValueError): adapters.inventory_v2(db)
    assert core.rows('model')==[old]

def test_llamacpp_single_snapshot(db):
    with patch('lab.adapters.fetch',return_value={'data':[{'id':'new','meta':{'size':42}}]}) as fetch:
        result=adapters.inventory_v2(db)
        assert fetch.call_count==1
    assert core.rows('model')==[]
    core.reconcile_inventory(db,result)
    assert core.get('model','fixture:new')['size']==42

def test_atomic_rollback_on_invalid_record(db):
    old={'id':'fixture:old','endpoint':'fixture','installed':True}
    core.put('model',old['id'],old)
    with pytest.raises(ValueError):
        core.reconcile_inventory(db,[{'id':'fixture:new','endpoint':'fixture','installed':True},{'id':'fixture:bad','endpoint':'fixture','size':float('nan')}])
    assert core.rows('model')==[old]

def test_missing_inventory_not_empty(db):
    with patch('lab.adapters.fetch',return_value={}):
        with pytest.raises(ValueError): adapters.inventory_v2(db)
