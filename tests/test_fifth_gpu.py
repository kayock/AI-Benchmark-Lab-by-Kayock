from unittest.mock import patch
from lab import core

def test_pci_normalization():
    assert core.pci_identity('00000000:01:00.0')==core.pci_identity('0000:01:00.0')
    assert core.pci_identity('0000:01:00.0')!=core.pci_identity('0000:02:00.0')
    assert core.pci_identity(None) is None

def test_nvidia_pci_evidence():
    row='0, GPU-x, Card, 1024, 512, 512, 0, 40, 10, 00000000:01:00.0'
    with patch('lab.core.command',return_value=row):
        g=core.nvidia_gpus()[0]
    assert g['pci_bus_id']=='00000000:01:00.0' and g['free_mib']==512

def test_legacy_nvidia_query():
    row='0, GPU-x, Card, 1024, 512, 512, 0, 40, 10'
    with patch('lab.core.command',side_effect=[None,row]):
        g=core.nvidia_gpus()[0]
    assert 'pci_bus_id' not in g
