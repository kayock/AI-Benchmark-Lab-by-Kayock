"""Verify the local environment without installing, upgrading or starting a server."""
import argparse
import hashlib
import json
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def manifest():
    return {'python':list(sys.version_info[:3]),
            'inputs':{name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
                      for name in ('constraints.txt','requirements.txt')},
            'packages':{name:version(name) for name in ('fastapi','uvicorn','requests','psutil')}}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--record',action='store_true')
    args=parser.parse_args()
    if Path(sys.prefix).resolve()!=(ROOT/'.venv').resolve():
        raise SystemExit('Use the application virtual environment')
    marker=Path(sys.prefix)/'.lab-install-complete'
    current=manifest()
    if not args.record:
        if not marker.is_file() or json.loads(marker.read_text(encoding='utf-8'))!=current:
            raise SystemExit('Installation inputs changed; use a new extracted directory')
    subprocess.run([sys.executable,'-m','pip','check'],check=True)
    import fastapi, uvicorn, requests, psutil
    if args.record:
        temporary=marker.with_suffix('.tmp')
        temporary.write_text(json.dumps(current,sort_keys=True)+'\n',encoding='utf-8')
        temporary.replace(marker)
    print('Installation dependencies verified')

if __name__=='__main__': main()
