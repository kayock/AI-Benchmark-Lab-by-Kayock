from lab.upgrade import hardware_key, TASK_CATEGORIES
from lab.downloads import digest
import pytest

def test_gpu_order_independent():
    a={'id':'a','total_mib':4}; b={'id':'b','total_mib':8}
    assert hardware_key({'gpus':[a,b]})==hardware_key({'gpus':[b,a]})

def test_executable_coding_evidence():
    assert 'coding_execution' in TASK_CATEGORIES['coding']

def test_checksum_cancellation(tmp_path):
    p=tmp_path/'weights.gguf'; p.write_bytes(b'fixture')
    with pytest.raises(InterruptedError): digest(p,lambda:True)
    assert p.read_bytes()==b'fixture'

from lab.upgrade import hybrid_layer_plan

def test_hybrid_rejects_fractional_gpu_pool():
    assert hybrid_layer_plan(100,0,10,[9,9],90,0,'cpu') is None

def test_hybrid_cpu_kv_and_whole_layers():
    result=hybrid_layer_plan(100,20,10,[35,25],75,5,'cpu')
    assert result=={'gpu':[30,20],'cpu_bytes':75,'cpu_layers':5}

def test_hybrid_gpu_kv_reserved_on_single_device():
    assert hybrid_layer_plan(100,30,10,[20,20],100,0,'gpu') is None
    result=hybrid_layer_plan(100,30,10,[55,25],85,5,'gpu')
    assert result=={'gpu':[50,0],'cpu_bytes':85,'cpu_layers':8}

from lab.bench import tool_turn_complete

def test_truncated_tool_turn():
    assert not tool_turn_complete({'finish_reason':'length'}, {})
    assert not tool_turn_complete({'completion_tokens':256}, {})
    assert tool_turn_complete({'completion_tokens':255}, {})
    assert tool_turn_complete({}, {})

from lab import core
from lab.downloads import reset_partials

def test_reset_retains_verified_weights(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'ROOT',tmp_path)
    model={'id':'hf:fixture','source':'huggingface','revision':'a'*40,'files':[{'name':'model.gguf'}]}
    root=tmp_path/'downloads'/core.fingerprint([model['id'],model['revision']])
    root.mkdir(parents=True)
    final=root/'model.gguf'; final.write_bytes(b'verified')
    partial=root/'model.gguf.part'; partial.write_bytes(b'bad')
    assert reset_partials(model)=={'removed':['model.gguf.part']}
    assert final.read_bytes()==b'verified' and not partial.exists()
    assert reset_partials(model)=={'removed':[]}
