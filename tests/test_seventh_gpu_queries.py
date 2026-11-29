from unittest.mock import patch
from lab import core

BASE='0,GPU-a,Fixture,1024,512,512,20,40,30,0000:01:00.0'
CLOCK='GPU-a,1000,2000,75,0x20'

def test_combined_query_preserves_fields_in_one_process():
    with patch('lab.core.command',return_value=BASE+',1000,2000,75,0x20') as command:
        gpu=core.nvidia_snapshot()[0]
    assert command.call_count==1
    assert gpu['pci_bus_id']=='0000:01:00.0'
    assert gpu['used_mib']==512 and gpu['graphics_clock_mhz']==1000
    assert gpu['thermal_throttle_active'] is True

def test_combined_query_falls_back_to_independent_clocks():
    with patch('lab.core.command',side_effect=[None,BASE,CLOCK]) as command:
        gpu=core.nvidia_snapshot()[0]
    assert command.call_count==3
    assert gpu['memory_clock_mhz']==2000 and gpu['power_limit_watts']==75

def test_older_driver_without_pci_or_optional_clocks():
    with patch('lab.core.command',side_effect=[None,None,BASE.rsplit(',',1)[0],None]) as command:
        gpu=core.nvidia_snapshot()[0]
    assert command.call_count==4
    assert gpu['id']=='GPU-a' and 'pci_bus_id' not in gpu
    assert 'thermal_throttle_active' not in gpu

def test_unsupported_optional_values_do_not_hide_gpu():
    with patch('lab.core.command',return_value=BASE+',N/A,N/A,N/A,N/A'):
        gpu=core.nvidia_snapshot()[0]
    assert gpu['id']=='GPU-a' and 'graphics_clock_mhz' not in gpu

def test_partial_combined_snapshot_retries_full_inventory():
    second=BASE.replace('0,GPU-a','1,GPU-b').replace('01:00.0','02:00.0')
    with patch('lab.core.command',side_effect=[BASE+',1000,2000,75,0x20\nmalformed',BASE+'\n'+second,CLOCK]):
        gpus=core.nvidia_snapshot()
    assert [g['id'] for g in gpus]==['GPU-a','GPU-b']
    assert 'graphics_clock_mhz' not in gpus[1]
