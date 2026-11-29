import struct
import pytest
from lab.gguf import parse_prefix

def string(b):
    return struct.pack('<Q',len(b))+b

def metadata(t,raw):
    return b'GGUF'+struct.pack('<IQQ',3,0,1)+string(b'general.test')+struct.pack('<I',t)+raw

@pytest.mark.parametrize('t,raw',[
    (7,b'\x02'),
    (9,struct.pack('<IQ',7,2)+b'\x00\x02'),
    (9,struct.pack('<IQ',8,1)+string(b'\xff')),
    (9,struct.pack('<IQf',6,1,float('nan'))),
    (9,struct.pack('<IQd',12,1,float('inf'))),
])
def test_invalid_metadata_rejected(t,raw):
    with pytest.raises(ValueError):
        parse_prefix(metadata(t,raw))

def test_valid_arrays_and_truncated_prefix():
    raw=metadata(9,struct.pack('<IQ',8,1)+string('café'.encode()))
    assert parse_prefix(raw)==({},True)
    assert parse_prefix(raw[:-1])==({},False)
    assert parse_prefix(metadata(7,b'\x01'))==({'general.test':True},True)
