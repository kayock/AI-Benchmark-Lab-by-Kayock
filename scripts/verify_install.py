"""Verify the local environment without installing, upgrading or starting a server."""
import argparse
import base64
import hmac
import hashlib
import json
import subprocess
import sys
from importlib.metadata import distributions
import re
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def package_inventory():
    packages={}
    for dist in distributions():
        name=re.sub(r'[-_.]+','-',dist.metadata['Name']).lower()
        if name in packages: raise ValueError('Duplicate installed distribution: '+name)
        packages[name]=dist.version
    if not {'fastapi','uvicorn','requests','psutil'}.issubset(packages):
        raise ValueError('Required packages missing')
    return packages

def verify_distribution_files():
    """Check wheel RECORD hashes without trusting paths outside this venv."""
    root=Path(sys.prefix).resolve()
    checked=0
    for dist in distributions():
        if dist.files is None: raise ValueError('Missing distribution file inventory')
        for entry in dist.files:
            expected=entry.hash
            if expected is None: continue
            if expected.mode!='sha256': raise ValueError('Unsupported distribution file hash')
            path=Path(dist.locate_file(entry)).resolve()
            if not path.is_relative_to(root) or not path.is_file():
                raise ValueError('Invalid installed distribution file: '+str(entry))
            digest=hashlib.sha256()
            with path.open('rb') as source:
                for block in iter(lambda:source.read(1024*1024),b''):
                    digest.update(block)
            actual=base64.urlsafe_b64encode(digest.digest()).decode('ascii').rstrip('=')
            if not hmac.compare_digest(actual,expected.value):
                raise ValueError('Installed distribution hash mismatch: '+str(entry))
            checked+=1
    if not checked: raise ValueError('No distribution file hashes verified')
    return checked

def manifest():
    from install_locked import lock_path, locked_inventory
    lock=lock_path()
    inputs=['constraints.txt','requirements.txt']
    packages=package_inventory()
    if lock is not None:
        inputs.append(lock.relative_to(ROOT).as_posix())
        if packages!=locked_inventory(lock):
            raise ValueError('Installed package inventory differs from committed wheel lock')
    return {'python':list(sys.version_info[:3]),
            'inputs':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
                      for name in inputs},
            'packages':packages}

def check_dependencies():
    subprocess.run([sys.executable,'-m','pip','check'],check=True)
    print('Verified installed distribution file hashes:',verify_distribution_files())
    import fastapi, uvicorn, requests, psutil

def verify(marker,record=False):
    current=manifest()
    if marker.is_symlink(): raise ValueError('Unsafe installation marker')
    if record and marker.exists(): raise ValueError('Existing installation marker retained')
    if not record:
        if not marker.is_file() or json.loads(marker.read_text(encoding='utf-8'))!=current:
            raise ValueError('Installation inputs or package inventory changed; use a new extracted directory')
    check_dependencies()
    if record:
        temporary=None
        try:
            with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=marker.parent,delete=False) as f:
                temporary=Path(f.name)
                f.write(json.dumps(current,sort_keys=True)+'\n')
            # Publish without replacing a marker created by another installer.
            marker.hardlink_to(temporary)
        finally:
            if temporary is not None: temporary.unlink(missing_ok=True)
    print('Installation dependencies verified')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--record',action='store_true')
    args=parser.parse_args()
    if Path(sys.prefix).resolve()!=(ROOT/'.venv').resolve():
        raise SystemExit('Use the application virtual environment')
    verify(Path(sys.prefix)/'.lab-install-complete',args.record)

if __name__=='__main__': main()
