import os
import pytest
from lab.downloads import open_partial,partial_stamp

def test_partial_resume_preserves_prefix(tmp_path):
    p=tmp_path/'a.part'; p.write_bytes(b'abc')
    with open_partial(p,partial_stamp(p),3) as f: f.write(b'def')
    assert p.read_bytes()==b'abcdef'

def test_partial_replacement_refused(tmp_path):
    p=tmp_path/'a.part'; p.write_bytes(b'abc')
    stamp=partial_stamp(p)
    p.write_bytes(b'changed')
    with pytest.raises(ValueError,match='changed'): open_partial(p,stamp,0)
    assert p.read_bytes()==b'changed'

def test_partial_hardlink_refused_before_truncate(tmp_path):
    p=tmp_path/'a.part'; p.write_bytes(b'abc')
    stamp=partial_stamp(p)
    target=tmp_path/'other'
    try: os.link(p,target)
    except OSError: pytest.skip('hardlink unavailable')
    with pytest.raises(ValueError,match='Unsafe'): open_partial(p,stamp,0)
    assert target.read_bytes()==b'abc'

def test_new_partial_refuses_existing_file(tmp_path):
    p=tmp_path/'a.part'; p.write_bytes(b'preserve')
    with pytest.raises(ValueError,match='changed'): open_partial(p,None,0)
    assert p.read_bytes()==b'preserve'
