"""Explicit, bounded discovery of local GGUF files; no model loading."""
import os
import re
from pathlib import Path
from .core import fingerprint, now, put
from .gguf import LIMIT, parse_prefix, architecture

SHARD=re.compile(r'-(\d{5})-of-(\d{5})\.gguf$',re.I)

def scan_local(directory, max_entries=10000):
    if not isinstance(directory,str) or not directory.strip():
        raise ValueError('Explicit model directory required')
    root=Path(directory).expanduser().resolve(strict=True)
    if not root.is_dir(): raise ValueError('Model directory required')
    groups={}
    scanned=0
    truncated=False
    for base,dirs,files in os.walk(root,followlinks=False):
        dirs[:]=sorted(d for d in dirs if not (Path(base)/d).is_symlink())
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
            except OSError: continue
            match=SHARD.search(name)
            key=str(p.with_name(name[:match.start()]+'.gguf')) if match else str(p)
            groups.setdefault(key,[]).append((int(match[1]) if match else 1,int(match[2]) if match else 1,p,st))
        if truncated: break
    result=[]
    for key,parts in sorted(groups.items()):
        parts.sort(key=lambda x:x[0])
        complete=len({x[1] for x in parts})==1 and [x[0] for x in parts]==list(range(1,parts[0][1]+1))
        info={}; metadata_complete=False; error=None
        try:
            with parts[0][2].open('rb') as f:
                info,metadata_complete=parse_prefix(f.read(LIMIT))
        except (OSError,ValueError,EOFError) as exc:
            error=str(exc)
        files=[{'name':p.name,'path':str(p),'size':st.st_size,'mtime_ns':st.st_mtime_ns} for _,_,p,st in parts]
        cfg=architecture(info)
        q=re.search(r'(?:IQ[1-4]_[A-Z0-9_]+|Q[2-8]_[A-Z0-9_]+|BF16|F16|F32)(?=\.gguf|[-.])',key,re.I)
        item=dict(id='local:'+fingerprint(key),name=Path(key).name,source='local-gguf',local_present=True,installed=False,local_directory=str(root),files=files,size=sum(x['size'] for x in files) if complete else None,sharded=parts[0][1]>1,incomplete_shards=not complete,architecture=cfg.get('model_type'),architecture_config=cfg,max_context=cfg.get('max_position_embeddings'),quantization=q[0].upper() if q else None,parameters=info.get('general.parameter_count'),metadata_prefix_complete=metadata_complete,metadata_error=error,verified=now(),file_identity=fingerprint(files),identity_scope='path, size and modification time; not content hash')
        put('model',item['id'],item)
        result.append(item)
    return {'models':result,'scanned_entries':min(scanned,max_entries),'truncated':truncated}
