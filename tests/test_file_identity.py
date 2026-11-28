import os
from lab.file_identity import handle_stat,path_stat

def test_path_and_handle_identity_agree(tmp_path):
    p=tmp_path/'weights'
    p.write_bytes(b'weights')
    with p.open('rb') as stream:
        a=path_stat(p); b=handle_stat(stream.fileno())
    keys=('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns','st_nlink')
    assert tuple(getattr(a,k) for k in keys)==tuple(getattr(b,k) for k in keys)
    assert a.st_size==7 and a.st_nlink==1
