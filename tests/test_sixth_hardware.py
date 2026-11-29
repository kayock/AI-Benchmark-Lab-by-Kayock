from unittest.mock import patch
from lab import core

def test_production_hardware_reconciles_pci(tmp_path):
    root=tmp_path/'drm'; root.mkdir()
    for i,slot in enumerate(('0000:01:00.0','0000:02:00.0')):
        device=tmp_path/slot; device.mkdir()
        (device/'vendor').write_text('0x10de')
        card=root/f'card{i}'; card.mkdir()
        # Redirect the device path without requiring symlink privileges on Windows.
        (card/'device').mkdir()
        (card/'device'/'vendor').write_text('0x10de')
    from pathlib import Path
    original_resolve=Path.resolve
    def resolve(p,*a,**kw):
        if p.name=='device' and p.parent.parent==root:
            return tmp_path/('0000:01:00.0' if p.parent.name=='card0' else '0000:02:00.0')
        return original_resolve(p,*a,**kw)
    original_glob=Path.glob
    def glob(p,pattern):
        return original_glob(root if str(p)=='/sys/class/drm' or str(p).replace(chr(92),'/')=='/sys/class/drm' else p,pattern)
    def command(args):
        return '0,GPU-x,Card,1024,512,512,0,40,10,00000000:01:00.0' if 'pci.bus_id' in args[1] else None
    with patch('lab.core.platform.system',return_value='Linux'),patch('lab.core.command',side_effect=command),patch.object(Path,'glob',glob),patch.object(Path,'resolve',resolve):
        h=core.hardware()
    assert len(h['gpus'])==2
    assert h['gpus'][0]['pci_bus_id']=='00000000:01:00.0'
    assert h['gpus'][1]['id'].endswith('0000:02:00.0')

def test_production_windows_inventory_without_nvidia_smi():
    import json
    data=[{'Name':'AMD','PNPDeviceID':'amd'},None,{'Name':'NVIDIA','PNPDeviceID':'nv'}]
    with patch('lab.core.platform.system',return_value='Windows'),patch('lab.core.command',side_effect=lambda args:json.dumps(data) if args[0]=='powershell' else None):
        assert {g['id'] for g in core.hardware()['gpus']}=={'amd','nv'}

def test_invalid_nvidia_memory_not_capacity():
    with patch('lab.core.command',return_value='0,GPU-x,Card,1024,2048,-1,101,40,10,00000000:01:00.0'):
        g=core.nvidia_gpus()[0]
    assert g['free_mib'] is None and g['used_mib'] is None and g['utilization'] is None
