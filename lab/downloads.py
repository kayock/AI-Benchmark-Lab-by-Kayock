"""Explicit downloads from pinned catalog entries into lab-managed storage."""
import hashlib
import re
import shutil
import threading
from pathlib import Path
from urllib.parse import urlparse
from . import core

LOCK=threading.Lock()

def digest(path,cancel=lambda:False):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):
            if cancel(): raise InterruptedError('Checksum cancelled; files retained')
            h.update(chunk)
    return h.hexdigest()

def download_model(model, progress=lambda event: None, cancel=lambda: False):
    if model.get('source')!='huggingface' or model.get('incomplete_shards') or not model.get('files'):
        raise ValueError('Complete discovered Hugging Face model required')
    revision=model.get('revision') or ''
    if not re.fullmatch(r'[0-9a-fA-F]{40}',revision): raise ValueError('Immutable commit revision required')
    files=model['files']; names=set()
    for item in files:
        name=Path(item['name']).name
        u=urlparse(item.get('download_url') or '')
        if not name.lower().endswith('.gguf') or name in names or '\\' in name or ':' in name:
            raise ValueError('Invalid or duplicate model filename')
        names.add(name)
        if u.scheme!='https' or u.netloc!='huggingface.co' or '/resolve/'+revision+'/' not in u.path or u.query or u.fragment:
            raise ValueError('Invalid pinned download URL')
        if not re.fullmatch(r'[a-fA-F0-9]{64}',item.get('sha256') or '') or type(item.get('size')) is not int or item['size']<=0:
            raise ValueError('Expected SHA-256 and size required for every shard')
    with LOCK:
        root=core.ROOT/'downloads'/core.fingerprint([model['id'],revision])
        root.mkdir(parents=True,exist_ok=True)
        if root.resolve().parent!=(core.ROOT/'downloads').resolve(): raise ValueError('Unsafe download directory')
        pending=[]
        for item in files:
            final=root/Path(item['name']).name
            partial=final.with_suffix('.gguf.part')
            if final.is_symlink() or partial.is_symlink(): raise ValueError('Symbolic link in download destination')
            if final.exists():
                if final.stat().st_size==item['size'] and digest(final,cancel)==item['sha256'].lower(): continue
                raise ValueError('Existing destination failed verification; will not overwrite')
            offset=partial.stat().st_size if partial.exists() else 0
            if offset>item['size'] or (offset==item['size'] and digest(partial,cancel)!=item['sha256'].lower()):
                raise ValueError('Invalid partial file; explicit reset required: '+partial.name)
            pending.append((item,final,partial,offset))
        if shutil.disk_usage(root).free<sum(i['size']-o for i,_,_,o in pending):
            raise ValueError('Insufficient disk space')
        for item,final,partial,offset in pending:
            if cancel(): raise InterruptedError('Download cancelled; partial retained')
            progress({'file':final.name,'received':offset,'size':item['size']})
            if offset<item['size']:
                headers={'Accept-Encoding':'identity'}
                if offset: headers['Range']=f'bytes={offset}-'
                with core.requests.get(item['download_url'],headers=headers,stream=True,timeout=(10,60)) as r:
                    r.raise_for_status()
                    if urlparse(r.url).scheme!='https': raise ValueError('Insecure download redirect')
                    if offset and r.status_code==206:
                        if r.headers.get('Content-Range')!=f"bytes {offset}-{item['size']-1}/{item['size']}": raise ValueError('Invalid resume range')
                    elif r.status_code==200:
                        offset=0
                        if shutil.disk_usage(root).free+(partial.stat().st_size if partial.exists() else 0)<item['size']: raise ValueError('Insufficient disk space for restart')
                    else: raise ValueError('Unexpected download status')
                    with partial.open('ab' if offset else 'wb') as f:
                        for chunk in r.iter_content(1024*1024):
                            if cancel(): raise InterruptedError('Download cancelled; partial retained')
                            if offset+len(chunk)>item['size']: raise ValueError('Download exceeds expected size')
                            f.write(chunk); offset+=len(chunk)
                            progress({'file':final.name,'received':offset,'size':item['size']})
            if partial.stat().st_size!=item['size'] or digest(partial,cancel)!=item['sha256'].lower():
                raise ValueError('Incomplete download or checksum mismatch; partial retained')
            if cancel(): raise InterruptedError('Download cancelled; partial retained')
            partial.rename(final)
            progress({'file':final.name,'received':item['size'],'size':item['size'],'verified':True})
        result={'directory':str(root),'revision':revision,'verified':True,'files':[str(root/Path(i['name']).name) for i in files]}
        core.put('model',model['id'],{**model,'download_evidence':result,'local_present':True})
        return result

def reset_partials(model):
    """Remove only catalog-associated incomplete files, never verified weights."""
    revision=model.get('revision') or ''
    if model.get('source')!='huggingface' or not re.fullmatch(r'[0-9a-fA-F]{40}',revision) or not model.get('files'):
        raise ValueError('Pinned Hugging Face catalog entry required')
    with LOCK:
        parent=core.ROOT/'downloads'
        root=parent/core.fingerprint([model['id'],revision])
        if parent.is_symlink() or root.is_symlink(): raise ValueError('Unsafe download directory')
        if not root.exists(): return {'removed':[]}
        if root.resolve().parent!=parent.resolve(): raise ValueError('Unsafe download directory')
        candidates=[]
        for item in model['files']:
            name=Path(item['name']).name
            if not name.lower().endswith('.gguf') or '\\' in name or ':' in name:
                raise ValueError('Invalid model filename')
            partial=(root/name).with_suffix('.gguf.part')
            if partial.is_symlink() or (partial.exists() and not partial.is_file()):
                raise ValueError('Unsafe partial file')
            candidates.append(partial)
        removed=[]
        for partial in dict.fromkeys(candidates):
            if partial.exists():
                partial.unlink()
                removed.append(partial.name)
        return {'removed':removed}
