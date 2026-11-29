"""Verify the local environment without installing, upgrading or starting a server."""
import argparse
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

def manifest():
    return {'python':list(sys.version_info[:3]),
            'inputs':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
                      for name in ('constraints.txt','requirements.txt')},
            'packages':package_inventory()}

def check_dependencies():
    subprocess.run([sys.executable,'-m','pip','check'],check=True)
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
