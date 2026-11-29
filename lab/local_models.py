from .quantization import filename_quantization
"""Explicit, bounded discovery of local GGUF files; no model loading."""
import os
import re
import json
import threading
import stat
from pathlib import Path
from .core import fingerprint, now, transaction, encode_record
from .gguf import LIMIT, parse_prefix, architecture
from .file_identity import handle_stat, path_stat

SHARD=re.compile(r'-(\d{5})-of-(\d{5})\.gguf$',re.I)

# Serialize filesystem observations through publication, including overlapping
# parent/child directories whose catalog identities can coincide.
SCAN_LOCK=threading.Lock()

def scan_local(directory, max_entries=10000):
    with SCAN_LOCK:
        return _scan_local(directory,max_entries)

def publish_scan(root,result,complete):
    ids={m['id'] for m in result}
    with transaction() as c:
        c.execute('BEGIN IMMEDIATE')
        c.executemany('INSERT OR REPLACE INTO records VALUES(?,?,?)',
                      [('model',m['id'],encode_record(m)) for m in result])
        if complete:
            # Select only local records for this scan root. CASE guards
            # extraction against malformed legacy JSON without deleting it.
            candidates=c.execute("""SELECT id,body FROM records WHERE kind='model'
                AND CASE WHEN json_valid(body) THEN
                    json_extract(body,'$.source')='local-gguf'
                    AND json_extract(body,'$.local_directory')=?
                ELSE 0 END""",(str(root),)).fetchall()
            for row in candidates:
                old=json.loads(row['body'])
                if old.get('local_present') and row['id'] not in ids:
                    old.update(local_present=False,local_missing=now())
                    c.execute("UPDATE records SET body=? WHERE kind='model' AND id=?",(encode_record(old),row['id']))

def stat_identity(st):
    return (st.st_dev,st.st_ino,stat.S_IFMT(st.st_mode),st.st_size,st.st_mtime_ns,st.st_ctime_ns)

def handle_matches(observed,expected,windows=None):
    if windows is None: windows=os.name=='nt'
    if not windows: return stat_identity(observed)==stat_identity(expected)
    # Path and handle stat on Windows can expose different timestamp
    # precision and creation/change-time semantics. Only compare common
    # reliable fields across those interfaces; compare timestamps within
    # the same interface before/after reading instead.
    if observed.st_ino and expected.st_ino and observed.st_ino!=expected.st_ino: return False
    return stat.S_ISREG(observed.st_mode) and stat.S_ISREG(expected.st_mode) and observed.st_size==expected.st_size

def unchanged(path,original):
    try:
        return path.resolve(strict=True)==path and stat_identity(path_stat(path) if stat.S_ISREG(original.st_mode) else path.lstat())==stat_identity(original)
    except (OSError,RuntimeError,ValueError):
        return False

def same_directory_entries(path,expected):
    remaining=set(expected)
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                if entry.name not in remaining: return False
                remaining.remove(entry.name)
        return not remaining
    except OSError:
        return False

def _scan_local(directory, max_entries):
    if not isinstance(directory,str) or not directory.strip():
        raise ValueError('Explicit model directory required')
    root=Path(directory).expanduser().resolve(strict=True)
    if not root.is_dir(): raise ValueError('Model directory required')
    if type(max_entries) is not int or max_entries<0:
        raise ValueError('Invalid scan entry budget')
    groups={}
    scanned=0
    truncated=False
    incomplete=False
    pending=[root]
    directories=[]
    while pending and not truncated:
        base=pending.pop()
        try:
            before=base.lstat()
            if not stat.S_ISDIR(before.st_mode) or base.resolve(strict=True)!=base:
                incomplete=True
                continue
            children=[]
            names=set()
            with os.scandir(base) as entries:
                for entry in entries:
                    if scanned>=max_entries:
                        truncated=True
                        break
                    scanned+=1
                    names.add(entry.name)
                    try:
                        # DirEntry.stat on Windows may omit device/inode identity.
                        # Use it only to classify entries, not as identity evidence.
                        if entry.is_symlink(): continue
                        if entry.is_dir(follow_symlinks=False):
                            children.append(Path(entry.path))
                            continue
                        name=entry.name
                        if not name.lower().endswith('.gguf') or 'mmproj' in name.lower(): continue
                        p=Path(entry.path)
                        st=p.lstat()
                        if not stat.S_ISREG(st.st_mode): continue
                        st=path_stat(p)
                        if not stat.S_ISREG(st.st_mode):
                            incomplete=True
                            continue
                        match=SHARD.search(name)
                        key=str(p.with_name(name[:match.start()]+'.gguf')) if match else str(p)
                        groups.setdefault(key,[]).append((int(match[1]) if match else 1,int(match[2]) if match else 1,p,st))
                    except (OSError,ValueError):
                        incomplete=True
            directories.append((base,before,names))
            pending.extend(sorted(children,reverse=True))
        except (OSError,RuntimeError):
            incomplete=True
    result=[]
    for key,parts in sorted(groups.items()):
        parts.sort(key=lambda x:x[0])
        count=parts[0][1]
        complete=count>0 and len(parts)==count and all(x[1]==count and x[0]==i for i,x in enumerate(parts,1))
        info={}; metadata_complete=False; error=None
        if any(not unchanged(p,st) for _,_,p,st in parts):
            incomplete=True
            continue
        try:
            path=parts[0][2]
            expected=parts[0][3]
            flags=os.O_RDONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0)
            fd=os.open(path,flags)
            with os.fdopen(fd,'rb') as f:
                opened=handle_stat(f.fileno())
                if stat_identity(opened)!=stat_identity(expected) or not unchanged(path,expected):
                    incomplete=True
                    continue
                data=f.read(LIMIT)
                if stat_identity(handle_stat(f.fileno()))!=stat_identity(opened):
                    incomplete=True
                    continue
        except (OSError,ValueError):
            incomplete=True
            continue
        try:
            info,metadata_complete=parse_prefix(data)
        except (ValueError,EOFError) as exc:
            error=str(exc)
        if any(not unchanged(p,st) for _,_,p,st in parts):
            incomplete=True
            continue
        files=[{'name':p.name,'path':str(p),'size':st.st_size,'mtime_ns':st.st_mtime_ns} for _,_,p,st in parts]
        cfg=architecture(info)
        q=filename_quantization(key)
        item=dict(id='local:'+fingerprint(key),name=Path(key).name,source='local-gguf',local_present=True,installed=False,local_directory=str(root),files=files,size=sum(x['size'] for x in files) if complete else None,sharded=parts[0][1]>1,incomplete_shards=not complete,architecture=cfg.get('model_type'),architecture_config=cfg,max_context=cfg.get('max_position_embeddings'),quantization=q,parameters=info.get('general.parameter_count'),metadata_prefix_complete=metadata_complete,metadata_error=error,verified=now(),file_identity=fingerprint(files),identity_scope='path, size and modification time; not content hash')
        result.append(item)
    # A changed directory invalidates absence evidence, even if the observed
    # model files themselves survived inspection.
    if not truncated and not incomplete:
        # Windows directory timestamps can be deferred or cached. Recheck
        # bounded membership rather than trusting timestamps alone.
        for path,st,names in directories:
            if not unchanged(path,st) or not same_directory_entries(path,names):
                incomplete=True
                break
    # Publication and absence reconciliation either both commit or both roll back.
    publish_scan(root,result,not truncated and not incomplete)
    return {'models':result,'scanned_entries':min(scanned,max_entries),'truncated':truncated,'incomplete':incomplete}
