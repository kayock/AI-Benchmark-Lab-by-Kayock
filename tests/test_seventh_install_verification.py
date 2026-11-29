import importlib.util
from pathlib import Path
import subprocess
import pytest

spec=importlib.util.spec_from_file_location('verify_install',Path(__file__).resolve().parents[1]/'scripts/verify_install.py')
verify_install=importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify_install)

def test_failed_verification_never_creates_marker(tmp_path,monkeypatch):
    marker=tmp_path/'complete'
    monkeypatch.setattr(verify_install,'manifest',lambda:{'packages':{'fixture':'1'}})
    def fail(): raise subprocess.CalledProcessError(1,['pip','check'])
    monkeypatch.setattr(verify_install,'check_dependencies',fail)
    with pytest.raises(subprocess.CalledProcessError): verify_install.verify(marker,True)
    assert not marker.exists()
    assert list(tmp_path.iterdir())==[]

def test_transitive_drift_and_rerun_preserve_marker(tmp_path,monkeypatch):
    marker=tmp_path/'complete'
    inventory={'packages':{'direct':'1','transitive':'2'}}
    monkeypatch.setattr(verify_install,'manifest',lambda:inventory)
    monkeypatch.setattr(verify_install,'check_dependencies',lambda:None)
    verify_install.verify(marker,True)
    before=marker.read_bytes()
    verify_install.verify(marker)
    with pytest.raises(ValueError,match='retained'): verify_install.verify(marker,True)
    inventory['packages']['transitive']='3'
    with pytest.raises(ValueError,match='inventory changed'): verify_install.verify(marker)
    assert marker.read_bytes()==before

def test_package_inventory_normalizes_and_detects_duplicates(monkeypatch):
    from types import SimpleNamespace
    names=['fastapi','uvicorn','requests','psutil','Example_Package']
    ds=[SimpleNamespace(metadata={'Name':n},version='1') for n in names]
    monkeypatch.setattr(verify_install,'distributions',lambda:ds)
    assert verify_install.package_inventory()['example-package']=='1'
    ds.append(SimpleNamespace(metadata={'Name':'example.package'},version='2'))
    with pytest.raises(ValueError,match='Duplicate'): verify_install.package_inventory()
