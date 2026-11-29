from .quantization import filename_quantization
"""Explicit, bounded discovery of local GGUF files; no model loading."""
import os
import re
import json
import threading
from pathlib import Path
from .core import fingerprint, now, transaction, encode_record
from .gguf import LIMIT, parse_prefix, architecture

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
            for row in c.execute("SELECT id,body FROM records WHERE kind='model'").fetchall():
                old=json.loads(row['body'])
                if old.get('source')=='local-gguf' and old.get('local_directory')==str(root) and old.get('local_present') and row['id'] not in ids:
                    old.update(local_present=False,local_missing=now())
                    c.execute("UPDATE records SET body=? WHERE kind='model' AND id=?",(encode_record(old),row['id']))

def _scan_local(directory, max_entries):
    if not isinstance(directory,str) or not directory.strip():
        raise ValueError('Explicit model directory required')
    root=Path(directory).expanduser().resolve(strict=True)
    if not root.is_dir(): raise ValueError('Model directory required')
    groups={}
    scanned=0
    truncated=False
    incomplete=False
    def walk_error(exc):
        nonlocal incomplete
        incomplete=True
    for base,dirs,files in os.walk(root,followlinks=False,onerror=walk_error):
        dirs[:]=sorted(d for d in dirs if not (Path(base)/d).is_symlink())
        scanned+=len(dirs)
        if scanned>max_entries:
            truncated=True
            break
        for name in sorted(files):
            scanned+=1
            if scanned>max_entries:
                truncated=True
                break
            p=Path(base)/name
            if not name.lower().endswith('.gguf') or 'mmproj' in name.lower() or p.is_symlink(): continue
            try:
                st=p.stat()
                if not p.is_file(): continue
            except OSError:
                incomplete=True
                continue
            match=SHARD.search(name)
            key=str(p.with_name(name[:match.start()]+'.gguf')) if match else str(p)
            groups.setdefault(key,[]).append((int(match[1]) if match else 1,int(match[2]) if match else 1,p,st))
        if truncated: break
    result=[]
    for key,parts in sorted(groups.items()):
        parts.sort(key=lambda x:x[0])
        count=parts[0][1]
        complete=count>0 and len(parts)==count and all(x[1]==count and x[0]==i for i,x in enumerate(parts,1))
        info={}; metadata_complete=False; error=None
        try:
            with parts[0][2].open('rb') as f:
                info,metadata_complete=parse_prefix(f.read(LIMIT))
        except (OSError,ValueError,EOFError) as exc:
            error=str(exc)
        files=[{'name':p.name,'path':str(p),'size':st.st_size,'mtime_ns':st.st_mtime_ns} for _,_,p,st in parts]
        cfg=architecture(info)
        q=filename_quantization(key)
        item=dict(id='local:'+fingerprint(key),name=Path(key).name,source='local-gguf',local_present=True,installed=False,local_directory=str(root),files=files,size=sum(x['size'] for x in files) if complete else None,sharded=parts[0][1]>1,incomplete_shards=not complete,architecture=cfg.get('model_type'),architecture_config=cfg,max_context=cfg.get('max_position_embeddings'),quantization=q,parameters=info.get('general.parameter_count'),metadata_prefix_complete=metadata_complete,metadata_error=error,verified=now(),file_identity=fingerprint(files),identity_scope='path, size and modification time; not content hash')
        result.append(item)
    # Publication and absence reconciliation either both commit or both roll back.
    publish_scan(root,result,not truncated and not incomplete)
    return {'models':result,'scanned_entries':min(scanned,max_entries),'truncated':truncated,'incomplete':incomplete}
