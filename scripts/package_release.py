"""Create a deterministic source ZIP from committed Git blobs, not the worktree."""
import hashlib
import json
import subprocess
import re
import unicodedata
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
ROOT_FILES={'VERSION','README.md','CHANGELOG.md','COMPLETION.md','LICENSE','config.example.json','constraints.txt','requirements.txt','requirements-dev.txt','pytest.ini','install.sh','install.bat','start.sh','start.bat','stop.sh','stop.bat'}
SOURCE_DIRS={'lab','tests','browser_tests','scripts','static'}
def permitted(name):
    path=PurePosixPath(name)
    return name in ROOT_FILES or name in {'release/seventh-audit-plan.md','release/reporting-performance-46235621129.json','release/streaming-performance-46236681450.json'} or name in {'locks/linux-3.10.txt','locks/linux-3.12.txt','locks/windows-3.10.txt','locks/windows-3.12.txt'} or (len(path.parts)>1 and path.parts[0] in SOURCE_DIRS and path.suffix in ('.py','.html','.css','.js') and not any(x.startswith('.') or x=='__pycache__' for x in path.parts))
def validate_archive_names(names):
    """Reject names with ambiguous or unsafe extraction on Windows or POSIX."""
    seen={}
    for name in names:
        parts=name.split('/')
        for part in parts:
            if (not part or part in ('.','..') or part.endswith((' ','.'))
                or any(ord(c)<32 or ord(c)==127 or c in '<>:"\\|?*' for c in part)
                or re.fullmatch(r'(?:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])',part.split('.')[0].rstrip(' '),re.I)):
                raise RuntimeError('Unsafe archive path: '+name)
        for i in range(1,len(parts)+1):
            raw='/'.join(parts[:i])
            key=unicodedata.normalize('NFC',raw).casefold()
            is_file=i==len(parts)
            prior=seen.get(key)
            if prior is not None and (prior!=(raw,is_file) or is_file):
                raise RuntimeError('Colliding archive path: '+name)
            seen[key]=(raw,is_file)

def git(*args):
    return subprocess.check_output(['git',*args],cwd=ROOT)
def main():
    commit=git('rev-parse','HEAD').decode().strip()
    files={}
    for item in git('ls-tree','-rz',commit).split(b'\0'):
        if not item: continue
        meta,raw=item.split(b'\t',1)
        mode,kind,oid=meta.decode().split()
        name=raw.decode()
        if not permitted(name): continue
        if kind!='blob' or mode not in ('100644','100755'): raise RuntimeError('Unsafe source entry: '+name)
        files[name]=(mode,git('cat-file','blob',oid))
    if not ROOT_FILES.issubset(files): raise RuntimeError('Missing release root files')
    version=files['VERSION'][1].decode().strip()
    if not version or any(c not in '0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ.-' for c in version): raise RuntimeError('Invalid release version')
    prefix='AI-Benchmark-Lab-'+version
    names=sorted(files)
    manifest={'commit':commit,'version':version,'files':{n:hashlib.sha256(files[n][1]).hexdigest() for n in names}}
    files['SOURCE-MANIFEST.json']=('100644',(json.dumps(manifest,sort_keys=True,indent=2)+'\n').encode())
    names=sorted(files)
    validate_archive_names(names)
    out=ROOT/'dist'; out.mkdir(exist_ok=True)
    target=out/(prefix+'.zip')
    with ZipFile(target,'w',compression=ZIP_DEFLATED,compresslevel=9) as z:
        for name in names:
            mode,data=files[name]
            entry=ZipInfo(prefix+'/'+name,date_time=(1980,1,1,0,0,0))
            entry.create_system=3
            entry.external_attr=int(mode,8)<<16
            entry.compress_type=ZIP_DEFLATED
            z.writestr(entry,data)
    with ZipFile(target) as z:
        if z.testzip() is not None or z.namelist()!=[prefix+'/'+n for n in names]: raise RuntimeError('Archive verification failed')
        for name,digest in manifest['files'].items():
            if hashlib.sha256(z.read(prefix+'/'+name)).hexdigest()!=digest: raise RuntimeError('Source hash mismatch')
    digest=hashlib.sha256(target.read_bytes()).hexdigest()
    (out/(target.name+'.sha256')).write_text(digest+'  '+target.name+'\n')
    print(target.name,digest,len(names),'files',commit)
if __name__=='__main__': main()
