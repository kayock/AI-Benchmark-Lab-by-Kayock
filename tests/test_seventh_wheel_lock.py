import hashlib
import importlib.util
from pathlib import Path
import pytest
spec=importlib.util.spec_from_file_location('collect_wheel_lock',Path(__file__).resolve().parents[1]/'scripts/collect_wheel_lock.py')
lock=importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)

def test_candidate_lock_exact_hashes(tmp_path):
    wheel=tmp_path/'example_pkg-1.2-py3-none-any.whl'
    wheel.write_bytes(b'fixture')
    assert lock.wheel_locks({'example-pkg':'1.2'},[wheel])==(
        'example-pkg==1.2 --hash=sha256:'+hashlib.sha256(b'fixture').hexdigest()+'\n')

@pytest.mark.parametrize('name',['wrong-1.2-py3-none-any.whl','example_pkg-2.0-py3-none-any.whl','bad.txt'])
def test_unexpected_wheel_rejected(tmp_path,name):
    path=tmp_path/name
    path.write_bytes(b'fixture')
    with pytest.raises(ValueError): lock.wheel_locks({'example-pkg':'1.2'},[path])

def test_missing_or_duplicate_wheel_rejected(tmp_path):
    wheel=tmp_path/'example_pkg-1.2-py3-none-any.whl'
    wheel.write_bytes(b'fixture')
    for paths in ([],[wheel,wheel]):
        with pytest.raises(ValueError): lock.wheel_locks({'example-pkg':'1.2'},paths)
