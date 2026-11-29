from unittest.mock import patch
import pytest
from lab import bench

def test_queue_cleanup_rechecks_exact_model_key():
    ep={'id':'lmstudio','type':'openai','url':'http://localhost/v1'}
    owned={'instance'}
    registry={'group':(ep,'expected-key',owned)}
    with patch('lab.bench.unload_owned_lm_instance') as unload:
        bench.release_owned_instances(registry)
        unload.assert_called_once_with(ep,'instance',owned,'expected-key')
    assert registry=={}

def test_cleanup_refusal_preserves_ownership_record():
    registry={'group':({},'expected-key',{'instance'})}
    with patch('lab.bench.unload_owned_lm_instance',side_effect=ValueError('ownership changed')):
        with pytest.raises(ValueError,match='ownership changed'):
            bench.release_owned_instances(registry)
    assert registry['group'][2]=={'instance'}

def test_sampler_discards_probe_completed_after_stop():
    import threading
    stop=threading.Event()
    samples=[]
    def probe():
        stop.set()
        return {'gpus':[]}
    # Exercise the actual dynamic probe and fail on an unexpected repeat
    # instead of letting a stale mock create an endless sampling loop.
    with patch('lab.bench.hardware_sample',side_effect=probe) as sampled:
        worker=threading.Thread(target=bench.sample,args=(stop,samples),daemon=True)
        worker.start()
        try:
            worker.join(3)
            assert not worker.is_alive(), 'Sampler failed to stop after probe'
        finally:
            stop.set()
            worker.join(3)
        sampled.assert_called_once_with()
    assert samples==[]
