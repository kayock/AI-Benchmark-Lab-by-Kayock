"""Use the CI-qualified wheel locks on their matching platform/interpreter."""
import platform
import re
import subprocess
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def lock_path():
    os_name={'win32':'windows','linux':'linux'}.get(sys.platform)
    machine=platform.machine().lower()
    if os_name and machine in ('amd64','x86_64') and sys.version_info[:2] in ((3,10),(3,12)):
        return ROOT/'locks'/f'{os_name}-{sys.version_info.major}.{sys.version_info.minor}.txt'
    return None

def locked_inventory(lock):
    """Read only the deliberately narrow committed wheel-lock format."""
    packages={}
    for line in lock.read_text(encoding='utf-8').splitlines():
        if not line.strip() or line.lstrip().startswith('#'): continue
        match=re.fullmatch(r'([a-z0-9]+(?:-[a-z0-9]+)*)==([0-9][a-zA-Z0-9.!+_-]*) --hash=sha256:[0-9a-f]{64}',line)
        if not match or match[1] in packages:
            raise ValueError('Invalid or duplicate wheel lock entry')
        packages[match[1]]=match[2]
    if not {'pip','fastapi','uvicorn','requests','psutil'}.issubset(packages):
        raise ValueError('Incomplete wheel lock')
    return packages

def install():
    if Path(sys.prefix).resolve()!=(ROOT/'.venv').resolve():
        raise SystemExit('Use the application virtual environment')
    lock=lock_path()
    if lock is None:
        # Preserve support for other Python/platform combinations, explicitly
        # distinguish version-constrained installs from hash-qualified ones.
        print('No qualified wheel lock for this platform/interpreter; using version constraints',flush=True)
        commands=[['-c','constraints.txt','--upgrade','pip'],
                  ['-c','constraints.txt','-r','requirements.txt']]
    else:
        if not lock.is_file(): raise SystemExit('Required wheel lock missing')
        locked_inventory(lock)
        commands=[['--require-hashes','--force-reinstall','-r',str(lock)]]
    for command in commands:
        subprocess.run([sys.executable,'-m','pip','install','--only-binary=:all:',*command],cwd=ROOT,check=True)
    subprocess.run([sys.executable,'-m','pip','uninstall','-y','setuptools'],check=True)

if __name__=='__main__': install()
