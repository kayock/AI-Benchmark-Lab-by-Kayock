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
