import importlib.util
from pathlib import Path
import sys
import pytest

SCRIPTS=Path(__file__).resolve().parents[1]/'scripts'
spec=importlib.util.spec_from_file_location('install_locked',SCRIPTS/'install_locked.py')
locked=importlib.util.module_from_spec(spec)
spec.loader.exec_module(locked)
spec=importlib.util.spec_from_file_location('verify_install_lock_fixture',SCRIPTS/'verify_install.py')
verify=importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

def fixture(tmp_path,monkeypatch):
    lock=tmp_path/'fixture.txt'
    packages={n:'1.0' for n in ('pip','fastapi','uvicorn','requests','psutil')}
    lock.write_text(''.join(f'{n}=={v} --hash=sha256:'+('a'*64)+'\n' for n,v in packages.items()),encoding='utf-8')
    for name in ('constraints.txt','requirements.txt'): (tmp_path/name).write_text('fixture')
    monkeypatch.setitem(sys.modules,'install_locked',locked)
    monkeypatch.setattr(locked,'lock_path',lambda:lock)
    monkeypatch.setattr(verify,'ROOT',tmp_path)
    monkeypatch.setattr(verify,'package_inventory',lambda:packages)
    return lock,packages

def test_exact_locked_inventory_required(tmp_path,monkeypatch):
    lock,packages=fixture(tmp_path,monkeypatch)
    assert verify.manifest()['packages']==packages
    packages['unexpected']='1.0'
    with pytest.raises(ValueError,match='differs'): verify.manifest()
    del packages['unexpected']
    packages['pip']='2.0'
    with pytest.raises(ValueError,match='differs'): verify.manifest()

def test_invalid_duplicate_lock_rejected(tmp_path,monkeypatch):
    lock,_=fixture(tmp_path,monkeypatch)
    first=lock.read_text().splitlines()[0]
    with lock.open('a') as f: f.write(first+'\n')
    with pytest.raises(ValueError,match='duplicate'): locked.locked_inventory(lock)

def test_qualified_install_forces_hash_checked_reinstall(tmp_path,monkeypatch):
    lock,_=fixture(tmp_path,monkeypatch)
    monkeypatch.setattr(locked,'ROOT',tmp_path)
    monkeypatch.setattr(sys,'prefix',str(tmp_path/'.venv'))
    commands=[]
    monkeypatch.setattr(locked.subprocess,'run',lambda args,**kwargs:commands.append(args))
    locked.install()
    assert '--require-hashes' in commands[0] and '--force-reinstall' in commands[0]
    assert str(lock) in commands[0]
    assert commands[1][-2:]==['-y','setuptools']
