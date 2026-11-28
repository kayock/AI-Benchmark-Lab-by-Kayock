import os
import pytest
from unittest.mock import patch
from types import SimpleNamespace
from lab import core,managed,downloads

def test_new_records_reject_nonfinite(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'db.sqlite'); core.init()
    core.put('model','m',{'size':1})
    with pytest.raises(ValueError): core.put('model','m',{'size':float('nan')})
    with pytest.raises(ValueError): core.update_record('model','m',lambda old:{'size':float('inf')})
    assert core.get('model','m')=={'size':1}

def test_exited_child_status(monkeypatch):
    monkeypatch.setattr(managed,'STATE',{'status':'ready'})
    monkeypatch.setattr(managed,'CHILD',SimpleNamespace(poll=lambda:2,returncode=2))
    with patch('lab.managed.abandoned_record',return_value=None):
        result=managed.status()
    assert result['status']=='exited' and result['running'] is False

def test_runtime_log_regular_file(tmp_path):
    path=tmp_path/'runtime.log'
    path.write_bytes(b'old')
    with managed.open_runtime_log(path) as f: f.write(b'new')
    assert path.read_bytes()==b'new'

def test_reset_linked_partial_refused(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'ROOT',tmp_path)
    model={'id':'m','source':'huggingface','revision':'a'*40,'files':[{'name':'x.gguf'}]}
    root=tmp_path/'downloads'/core.fingerprint(['m','a'*40]); root.mkdir(parents=True)
    target=tmp_path/'unrelated'; target.write_bytes(b'keep')
    partial=root/'x.gguf.part'
    try: os.link(target,partial)
    except OSError: pytest.skip('Hardlinks unavailable')
    with pytest.raises(ValueError): downloads.reset_partials(model)
    assert target.read_bytes()==b'keep' and partial.exists()
