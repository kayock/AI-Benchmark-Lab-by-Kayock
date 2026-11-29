import base64
import hashlib
import importlib.util
from pathlib import Path
from types import SimpleNamespace
import pytest

spec=importlib.util.spec_from_file_location('verify_install_hashes',Path(__file__).resolve().parents[1]/'scripts/verify_install.py')
verify=importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

def fixture(tmp_path,monkeypatch):
    root=tmp_path/'venv'
    root.mkdir()
    path=root/'module.py'
    path.write_bytes(b'original')
    value=base64.urlsafe_b64encode(hashlib.sha256(b'original').digest()).decode().rstrip('=')
    entry=SimpleNamespace(hash=SimpleNamespace(mode='sha256',value=value))
    dist=SimpleNamespace(files=[entry],locate_file=lambda entry:path)
    monkeypatch.setattr(verify.sys,'prefix',str(root))
    monkeypatch.setattr(verify,'distributions',lambda:[dist])
    return path,dist

def test_installed_record_hash_validation(tmp_path,monkeypatch):
    path,dist=fixture(tmp_path,monkeypatch)
    assert verify.verify_distribution_files()==1
    path.write_bytes(b'tampered')
    with pytest.raises(ValueError,match='hash mismatch'): verify.verify_distribution_files()

def test_installed_record_outside_venv_rejected(tmp_path,monkeypatch):
    path,dist=fixture(tmp_path,monkeypatch)
    outside=tmp_path/'outside.py'
    outside.write_bytes(b'original')
    dist.locate_file=lambda entry:outside
    with pytest.raises(ValueError,match='Invalid installed'): verify.verify_distribution_files()

def test_missing_inventory_rejected(tmp_path,monkeypatch):
    path,dist=fixture(tmp_path,monkeypatch)
    dist.files=None
    with pytest.raises(ValueError,match='Missing distribution'): verify.verify_distribution_files()
