import hashlib
import os
import pytest
from lab import downloads

def pair(tmp_path):
    final=tmp_path/'model.gguf'
    partial=tmp_path/'model.gguf.part'
    final.write_bytes(b'abc')
    try: os.link(final,partial)
    except OSError: pytest.skip('hardlink unavailable')
    return final,partial,{'size':3,'sha256':hashlib.sha256(b'abc').hexdigest()}

def test_recover_valid_publication(tmp_path):
    final,partial,item=pair(tmp_path)
    downloads.recover_publication(final,partial,item,lambda:False)
    assert final.read_bytes()==b'abc'
    assert not partial.exists()

def test_recover_refuses_replaced_partial(tmp_path,monkeypatch):
    final,partial,item=pair(tmp_path)
    original=downloads.digest
    def replace(path,cancel):
        result=original(path,cancel)
        partial.unlink()
        partial.write_bytes(b'new')
        return result
    monkeypatch.setattr(downloads,'digest',replace)
    with pytest.raises(ValueError,match='identity changed'):
        downloads.recover_publication(final,partial,item,lambda:False)
    assert partial.read_bytes()==b'new'
    assert final.read_bytes()==b'abc'

def test_recovery_cancellation_preserves_both_links(tmp_path):
    final,partial,item=pair(tmp_path)
    with pytest.raises(InterruptedError):
        downloads.recover_publication(final,partial,item,lambda:True)
    assert final.samefile(partial)
