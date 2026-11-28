import struct
import pytest
from lab import core,gguf,upgrade

def field(name,value):
    key=name.encode()
    return struct.pack('<Q',len(key))+key+struct.pack('<If',6,value)

def prefix(*fields):
    return b'GGUF'+struct.pack('<IQQ',3,0,len(fields))+b''.join(fields)

def test_duplicate_metadata_rejected():
    with pytest.raises(ValueError,match='Duplicate'):
        gguf.parse_prefix(prefix(field('general.test',1),field('general.test',2)))

def test_nonfinite_metadata_rejected():
    with pytest.raises(ValueError,match='Nonfinite'):
        gguf.parse_prefix(prefix(field('general.test',float('nan'))))

def test_bad_architecture_is_unknown():
    assert upgrade.kv_bytes({'architecture_config':{'text_config':'invalid'}},4096) is None
    assert upgrade.kv_bytes({'architecture_config':[]},4096) is None

def test_nonfinite_hardware_number_is_unknown():
    assert core.num('nan') is None
    assert core.num('inf') is None

def test_transaction_closes_connection(tmp_path,monkeypatch):
    import sqlite3
    monkeypatch.setattr(core,'DB',tmp_path/'test.sqlite')
    with core.transaction() as c:
        c.execute('CREATE TABLE test (value INTEGER)')
    with pytest.raises(sqlite3.ProgrammingError):
        c.execute('SELECT * FROM test')
