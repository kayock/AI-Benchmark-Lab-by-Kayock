from unittest.mock import patch
from lab import core,bench,adapters

def test_optional_gpu_clocks():
    g=[{'id':'GPU-x','source':'nvidia-smi'}]
    with patch('lab.core.command',return_value='GPU-x, 1200, 5000, 75, 0x0000000000000020'):
        core.nvidia_clock_evidence(g)
    assert g[0]['graphics_clock_mhz']==1200
    assert g[0]['memory_clock_mhz']==5000
    assert g[0]['power_limit_watts']==75
    assert g[0]['thermal_throttle_active'] is True

def test_unsupported_gpu_clocks():
    g=[{'id':'GPU-x','source':'nvidia-smi'}]
    with patch('lab.core.command',return_value='GPU-x, N/A, N/A, N/A, N/A'):
        core.nvidia_clock_evidence(g)
    assert g==[{'id':'GPU-x','source':'nvidia-smi'}]

def test_sample_clock_summary():
    base={'ram_total':100,'ram_free':20,'cpu_percent':10}
    a={**base,'cpu_frequency_mhz':1000,'gpus':[{'id':'g','name':'g','graphics_clock_mhz':500,'thermal_throttle_active':False}]}
    b={**base,'cpu_frequency_mhz':2000,'gpus':[{'id':'g','name':'g','graphics_clock_mhz':800,'thermal_throttle_active':True}]}
    s=bench.summarize([a,b])
    assert s['min_cpu_frequency_mhz']==1000 and s['peak_cpu_frequency_mhz']==2000
    assert s['per_gpu']['g']['thermal_throttle_active_samples']==1
    assert s['per_gpu']['g']['thermal_throttle_samples']==2
    assert s['per_gpu']['g']['min_graphics_clock_mhz']==500

def test_runtime_version_optional():
    with patch('lab.adapters.fetch',return_value={'version':'0.6.0'}):
        assert adapters.ollama_runtime_version({})=='0.6.0'
    with patch('lab.adapters.fetch',return_value={'version':False}):
        assert adapters.ollama_runtime_version({}) is None
