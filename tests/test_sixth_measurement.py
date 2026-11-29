import threading
from unittest.mock import patch
from lab import bench
from lab.upgrade import repeated_job_evidence

def test_remote_sampler_not_started():
    with patch('lab.bench.threading.Thread') as thread:
        assert bench.start_sampler({'url':'http://192.0.2.1:8080/v1'},threading.Event(),[]) is None
        thread.assert_not_called()

def test_local_sampler_starts():
    with patch('lab.bench.threading.Thread') as thread:
        result=bench.start_sampler({'url':'http://127.0.0.1:8080/v1'},threading.Event(),[])
        assert result is thread.return_value
        result.start.assert_called_once()

def test_conflicting_duplicate_jobs_do_not_vote():
    a={'job':'a','categories':{'math':{'unique_scored_cases':5,'case_macro_accuracy':1}},'speed_samples':5,'generation_tps':10}
    b={**a,'generation_tps':20}
    c={**a,'job':'c','generation_tps':30}
    for groups in ([a,b,c],[c,b,a],[a,b,a,c]):
        assert repeated_job_evidence(groups,{'math'})==(5,1,30,1)
    assert repeated_job_evidence([a,b],{'math'})==(0,None,None,0)
