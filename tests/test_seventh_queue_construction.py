import importlib
import pytest
from lab.core import fingerprint
api=importlib.import_module('lab.app')

def test_queue_construction_work_scales_with_targets_and_trials(monkeypatch):
    ep={'id':'e','type':'ollama','url':'http://localhost:11434'}
    counts={'get':0,'validate':0,'order':0}
    validate=api.validate_settings
    order=api.ordered_suite
    def get(kind,key):
        assert (kind,key)==('endpoint','e')
        counts['get']+=1
        return ep
    def validated(settings):
        counts['validate']+=1
        return validate(settings)
    def ordered(suite,seed,trial):
        counts['order']+=1
        return order(suite,seed,trial)
    monkeypatch.setattr(api,'get',get)
    monkeypatch.setattr(api,'validate_settings',validated)
    monkeypatch.setattr(api,'ordered_suite',ordered)
    monkeypatch.setattr(api,'put',lambda *a:None)
    monkeypatch.setattr(api,'WAKE',type('Wake',(),{'set':lambda self:None})())
    cases=[['math',str(i),str(i)] for i in range(100)]
    job=api._queue({'mode':'custom','cases':cases,'trials':3,'order_seed':7,
                    'settings':{'timeout':333},'targets':[{'endpoint':'e','model':'a'},{'endpoint':'e','model':'b','settings':{'context':8192}}]})
    assert len(job['tasks'])==600
    assert counts=={'get':2,'validate':2,'order':3}
    assert all(t['endpoint_fingerprint']==fingerprint(ep) for t in job['tasks'])
    assert all(t['settings']['timeout']==333 for t in job['tasks'])
    assert [t['case'] for t in job['tasks'][:300]]==[t['case'] for t in job['tasks'][300:]]
    assert job['tasks'][0]['settings']['context']==4096
    assert job['tasks'][300]['settings']['context']==8192

def test_custom_optimization_forwards_cases(monkeypatch):
    ep={'id':'e','type':'ollama','url':'http://localhost:11434'}
    monkeypatch.setattr(api,'get',lambda *a:ep)
    monkeypatch.setattr(api,'put',lambda *a:None)
    monkeypatch.setattr(api,'WAKE',type('Wake',(),{'set':lambda self:None})())
    cases=[['math','2+2','4']]
    job=api.optimization({'endpoint':'e','model':'m','matrix':{'context':[4096,8192]},'mode':'custom','cases':cases})
    assert job['optimization'] is True
    assert [t['case'] for t in job['tasks']]==cases*2
    assert [t['settings']['context'] for t in job['tasks']]==[4096,8192]
