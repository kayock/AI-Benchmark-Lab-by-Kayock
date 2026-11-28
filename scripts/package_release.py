"""Create deterministic source ZIP from an explicit tracked-file allowlist."""
import hashlib
import subprocess
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
VERSION=(ROOT/'VERSION').read_text().strip()
PREFIX='AI-Benchmark-Lab-'+VERSION
ROOT_FILES={'VERSION','README.md','CHANGELOG.md','COMPLETION.md','LICENSE','config.example.json','constraints.txt','requirements.txt','requirements-dev.txt','pytest.ini','install.sh','install.bat','start.sh','start.bat','stop.sh','stop.bat'}
SOURCE_DIRS={'lab','tests','browser_tests','scripts','static'}
def permitted(name):
    path=Path(name)
    return name in ROOT_FILES or (len(path.parts)>1 and path.parts[0] in SOURCE_DIRS and path.suffix in ('.py','.html','.css','.js') and not any(x.startswith('.') or x=='__pycache__' for x in path.parts))
def main():
    names=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    names=sorted(n for n in names if n and permitted(n))
    if not ROOT_FILES.issubset(names): raise RuntimeError('Missing release root files')
    out=ROOT/'dist'; out.mkdir(exist_ok=True)
    target=out/(PREFIX+'.zip')
    with ZipFile(target,'w',compression=ZIP_DEFLATED,compresslevel=9) as z:
        for name in names:
            path=ROOT/name
            if path.is_symlink() or not path.is_file(): raise RuntimeError('Unsafe source file: '+name)
            entry=ZipInfo(PREFIX+'/'+name,date_time=(1980,1,1,0,0,0))
            entry.create_system=3
            entry.external_attr=((0o100755 if name.endswith('.sh') else 0o100644)<<16)
            entry.compress_type=ZIP_DEFLATED
            z.writestr(entry,path.read_bytes())
    with ZipFile(target) as z:
        if z.testzip() is not None or z.namelist()!=[PREFIX+'/'+n for n in names]: raise RuntimeError('Archive verification failed')
    digest=hashlib.sha256(target.read_bytes()).hexdigest()
    (out/(target.name+'.sha256')).write_text(digest+'  '+target.name+'\n')
    print(target.name,digest,len(names),'files')
if __name__=='__main__': main()
