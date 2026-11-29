"""Collect candidate wheel hashes for an already-qualified installed inventory.

Run in CI only. The generated lock is evidence for review, not a trusted lock
until its hashes have been reviewed and committed.
"""
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

def normalize(name):
    return re.sub(r'[-_.]+','-',name).lower()

def wheel_locks(packages,wheels):
    if not isinstance(packages,dict) or not packages:
        raise ValueError('Invalid package inventory')
    expected={}
    for name,version in packages.items():
        if not isinstance(name,str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',name):
            raise ValueError('Invalid normalized package name')
        if not isinstance(version,str) or not re.fullmatch(r'[0-9][a-zA-Z0-9.!+_-]*',version):
            raise ValueError('Invalid package version')
        expected[name]=version
    hashes={}
    for path in wheels:
        parts=path.name[:-4].split('-')
        if path.suffix!='.whl' or len(parts) not in (5,6):
            raise ValueError('Invalid wheel filename')
        name,version=normalize(parts[0]),parts[1]
        if name not in expected or expected[name]!=version or name in hashes:
            raise ValueError('Unexpected or duplicate wheel: '+path.name)
        digest=hashlib.sha256()
        with path.open('rb') as f:
            for block in iter(lambda:f.read(1024*1024),b''): digest.update(block)
        hashes[name]=digest.hexdigest()
    if set(hashes)!=set(expected): raise ValueError('Incomplete wheel inventory')
    return ''.join(f'{name}=={expected[name]} --hash=sha256:{hashes[name]}\n' for name in sorted(expected))

def main():
    marker=Path(sys.argv[1])
    target=Path(sys.argv[2])
    packages=json.loads(marker.read_text(encoding='utf-8'))['packages']
    # Validate before using the inventory as pip arguments.
    for name,version in packages.items():
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*',name) or not re.fullmatch(r'[0-9][a-zA-Z0-9.!+_-]*',version):
            raise ValueError('Invalid package identity')
    with tempfile.TemporaryDirectory() as directory:
        subprocess.run([sys.executable,'-m','pip','download','--only-binary=:all:','--no-deps',
                        '--dest',directory,*[f'{n}=={v}' for n,v in sorted(packages.items())]],check=True)
        lock=wheel_locks(packages,Path(directory).iterdir())
        target.write_text(lock,encoding='utf-8')
        print('Candidate wheel lock:\n'+lock)
        # Exercise hash enforcement independently of the package index.
        with tempfile.TemporaryDirectory() as checked:
            subprocess.run([sys.executable,'-m','pip','download','--no-index','--find-links',directory,
                            '--require-hashes','--only-binary=:all:','--no-deps','-r',str(target),
                            '--dest',checked],check=True)

if __name__=='__main__': main()
