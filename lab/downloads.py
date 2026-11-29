"""Explicit downloads from pinned catalog entries into lab-managed storage."""
import hashlib
import os
import stat
import re
import shutil
import threading
import unicodedata
from pathlib import Path
from urllib.parse import urlparse, urljoin
from . import core
from .file_identity import handle_stat,path_stat

LOCK=threading.Lock()

def digest(path,cancel=lambda:False):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):
            if cancel(): raise InterruptedError('Checksum cancelled; files retained')
            h.update(chunk)
    return h.hexdigest()

def partial_stamp(path):
    try:
        info=path_stat(path)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or path.is_symlink():
        raise ValueError('Unsafe partial file')
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)

def open_partial(path,expected,offset):
    """Validate the opened inode before any truncation or append."""
    flags=os.O_WRONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0)
    if expected is None: flags|=os.O_CREAT|os.O_EXCL
    if partial_stamp(path)!=expected: raise ValueError('Partial changed before download')
    fd=os.open(path,flags,0o600)
    try:
        info=handle_stat(fd)
        actual=partial_stamp(path)
        stamp=(info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink!=1 or actual!=stamp or (expected is not None and stamp!=expected):
            raise ValueError('Unsafe or changed partial file')
        if offset:
            if info.st_size!=offset: raise ValueError('Resume offset changed')
            os.lseek(fd,offset,os.SEEK_SET)
        else: os.ftruncate(fd,0)
        return os.fdopen(fd,'wb')
    except BaseException:
        os.close(fd)
        raise

def allowed_download_url(url):
    u=urlparse(url)
    host=u.hostname or ''
    return (u.scheme=='https' and u.username is None and u.password is None
            and u.port in (None,443) and not u.fragment
            and (host=='huggingface.co' or host.endswith('.huggingface.co')
                 or host=='hf.co' or host.endswith('.hf.co')
                 or host=='huggingfaceusercontent.com' or host.endswith('.huggingfaceusercontent.com')))

def open_download(url,headers,cancel,timeout=(10,60)):
    # Validate every destination before contacting it, not after following redirects.
    for _ in range(8):
        if cancel(): raise InterruptedError('Download cancelled; partial retained')
        if not allowed_download_url(url): raise ValueError('Untrusted download redirect')
        response=core.requests.get(url,headers=headers,stream=True,timeout=timeout,allow_redirects=False)
        if response.status_code not in (301,302,303,307,308):
            return response
        try:
            location=response.headers.get('Location')
            if not location: raise ValueError('Download redirect missing location')
            url=urljoin(url,location)
        finally: response.close()
    raise ValueError('Too many download redirects')

def recover_publication(final,partial,item,cancel):
    """Recheck both links after hashing an interrupted publication."""
    def linked_stamp(path):
        info=path_stat(path)
        if path.is_symlink() or not stat.S_ISREG(info.st_mode) or info.st_nlink!=2:
            raise ValueError('Interrupted publication identity changed')
        return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)
    before=linked_stamp(final)
    if linked_stamp(partial)!=before or before[2]!=item['size'] or digest(final,cancel)!=item['sha256'].lower():
        raise ValueError('Interrupted publication failed verification')
    if cancel(): raise InterruptedError('Download cancelled; files retained')
    if linked_stamp(final)!=before or linked_stamp(partial)!=before:
        raise ValueError('Interrupted publication identity changed')
    partial.unlink()
    after=partial_stamp(final)
    if after is None or after[:4]!=before[:4]:
        raise ValueError('Interrupted publication changed after unlink')

def destination_names(files):
    """Validate the entire flat destination namespace before touching disk."""
    if not isinstance(files,list) or not files: raise ValueError('Invalid model file manifest')
    seen=set()
    names=[]
    for item in files:
        raw=item.get('name') if isinstance(item,dict) else None
        if not isinstance(raw,str) or not raw or '\\' in raw:
            raise ValueError('Invalid model filename')
        parts=raw.split('/')
        if any(not p or p in ('.','..') for p in parts): raise ValueError('Invalid model filename')
        name=parts[-1]
        if (not name.lower().endswith('.gguf') or len(name.encode('utf-8'))>245
                or any(ord(c)<32 or c in '<>:"|?*' for c in name)
                or name.split('.')[0].rstrip(' ').upper() in
                {'CON','PRN','AUX','NUL','CONIN$','CONOUT$',*('COM'+n for n in '123456789¹²³'),*('LPT'+n for n in '123456789¹²³')}):
            raise ValueError('Invalid model filename')
        partial=Path(name).with_suffix('.gguf.part').name
        for candidate in (name,partial):
            key=unicodedata.normalize('NFC',candidate).casefold()
            if key in seen: raise ValueError('Invalid or duplicate model filename')
            seen.add(key)
        names.append(name)
    return names

def download_model(model, progress=lambda event: None, cancel=lambda: False):
    if model.get('source')!='huggingface' or model.get('incomplete_shards') or not model.get('files'):
        raise ValueError('Complete discovered Hugging Face model required')
    revision=model.get('revision') or ''
    if not re.fullmatch(r'[0-9a-fA-F]{40}',revision): raise ValueError('Immutable commit revision required')
    files=model['files']; names=destination_names(files)
    for item in files:
        u=urlparse(item.get('download_url') or '')
        if u.scheme!='https' or u.netloc!='huggingface.co' or '/resolve/'+revision+'/' not in u.path or u.query or u.fragment:
            raise ValueError('Invalid pinned download URL')
        if not re.fullmatch(r'[a-fA-F0-9]{64}',item.get('sha256') or '') or type(item.get('size')) is not int or item['size']<=0:
            raise ValueError('Expected SHA-256 and size required for every shard')
    with LOCK:
        parent=core.ROOT/'downloads'
        root=parent/core.fingerprint([model['id'],revision])
        if parent.is_symlink() or root.is_symlink(): raise ValueError('Unsafe download directory')
        root.mkdir(parents=True,exist_ok=True)
        if root.resolve().parent!=(core.ROOT/'downloads').resolve(): raise ValueError('Unsafe download directory')
        pending=[]
        verified_files={}
        for item,name in zip(files,names):
            final=root/name
            partial=final.with_suffix('.gguf.part')
            if final.is_symlink() or partial.is_symlink(): raise ValueError('Symbolic link in download destination')
            if final.is_file() and partial.is_file() and final.samefile(partial) and final.stat().st_nlink==2:
                recover_publication(final,partial,item,cancel)
            if any(p.exists() and (not p.is_file() or p.stat().st_nlink!=1) for p in (final,partial)): raise ValueError('Unsafe non-regular or linked destination')
            if final.exists():
                before=partial_stamp(final)
                if before and before[2]==item['size'] and digest(final,cancel)==item['sha256'].lower() and partial_stamp(final)==before:
                    verified_files[final]=before
                    continue
                raise ValueError('Existing destination failed verification; will not overwrite')
            stamp=partial_stamp(partial)
            offset=stamp[2] if stamp else 0
            if offset>item['size'] or (offset==item['size'] and digest(partial,cancel)!=item['sha256'].lower()):
                raise ValueError('Invalid partial file; explicit reset required: '+partial.name)
            pending.append((item,final,partial,offset,stamp))
        if shutil.disk_usage(root).free<sum(i['size']-o for i,_,_,o,_ in pending):
            raise ValueError('Insufficient disk space')
        for item,final,partial,offset,stamp in pending:
            if cancel(): raise InterruptedError('Download cancelled; partial retained')
            progress({'file':final.name,'received':offset,'size':item['size']})
            if offset<item['size']:
                headers={'Accept-Encoding':'identity'}
                if offset: headers['Range']=f'bytes={offset}-'
                with open_download(item['download_url'],headers,cancel) as r:
                    r.raise_for_status()
                    if urlparse(r.url).scheme!='https': raise ValueError('Insecure download redirect')
                    if offset and r.status_code==206:
                        if r.headers.get('Content-Range')!=f"bytes {offset}-{item['size']-1}/{item['size']}": raise ValueError('Invalid resume range')
                    elif r.status_code==200:
                        offset=0
                        if shutil.disk_usage(root).free+(partial.stat().st_size if partial.exists() else 0)<item['size']: raise ValueError('Insufficient disk space for restart')
                    else: raise ValueError('Unexpected download status')
                    with open_partial(partial,stamp,offset) as f:
                        for chunk in r.iter_content(1024*1024):
                            if cancel(): raise InterruptedError('Download cancelled; partial retained')
                            if offset+len(chunk)>item['size']: raise ValueError('Download exceeds expected size')
                            f.write(chunk); offset+=len(chunk)
                            progress({'file':final.name,'received':offset,'size':item['size']})
            verified_stamp=partial_stamp(partial)
            if not verified_stamp or verified_stamp[2]!=item['size'] or digest(partial,cancel)!=item['sha256'].lower():
                raise ValueError('Incomplete download or checksum mismatch; partial retained')
            if cancel(): raise InterruptedError('Download cancelled; partial retained')
            if partial_stamp(partial)!=verified_stamp: raise ValueError('Partial changed during checksum verification')
            # Atomic no-clobber publication. A competing destination is never overwritten.
            try: final.hardlink_to(partial)
            except FileExistsError: raise ValueError('Destination appeared during download; will not overwrite')
            if final.is_symlink() or partial.is_symlink() or not final.samefile(partial) or final.stat().st_nlink!=2:
                raise ValueError('Publication identity changed; inspect retained files')
            published=path_stat(final)
            if (published.st_dev,published.st_ino,published.st_size,published.st_mtime_ns)!=verified_stamp[:4]:
                raise ValueError('Published file differs from verified identity')
            partial.unlink()
            published_stamp=partial_stamp(final)
            if not published_stamp or published_stamp[:4]!=verified_stamp[:4]: raise ValueError('Published file changed after unlink')
            verified_files[final]=published_stamp
            progress({'file':final.name,'received':item['size'],'size':item['size'],'verified':True})
        if cancel(): raise InterruptedError('Download cancelled; verified files retained')
        for final,stamp in verified_files.items():
            if partial_stamp(final)!=stamp: raise ValueError('Verified shard changed before catalog publication')
        if len(verified_files)!=len(files): raise ValueError('Incomplete verified shard evidence')
        result={'directory':str(root),'revision':revision,'verified':True,'files':[str(root/name) for name in names]}
        def merge(current):
            from .upgrade import same_catalog_revision
            if current is not None and not same_catalog_revision(current,model):
                raise ValueError('Catalog revision changed during download; verified files retained in revision directory')
            return {**(current or model),'download_evidence':result,'local_present':True}
        core.update_record('model',model['id'],merge)
        return result

def reset_partials(model):
    """Remove only catalog-associated incomplete files, never verified weights."""
    revision=model.get('revision') or ''
    if model.get('source')!='huggingface' or not re.fullmatch(r'[0-9a-fA-F]{40}',revision) or not model.get('files'):
        raise ValueError('Pinned Hugging Face catalog entry required')
    names=destination_names(model['files'])
    with LOCK:
        parent=core.ROOT/'downloads'
        root=parent/core.fingerprint([model['id'],revision])
        if parent.is_symlink() or root.is_symlink(): raise ValueError('Unsafe download directory')
        if not root.exists(): return {'removed':[]}
        if root.resolve().parent!=parent.resolve(): raise ValueError('Unsafe download directory')
        candidates=[]
        for name in names:
            partial=(root/name).with_suffix('.gguf.part')
            if partial.is_symlink() or (partial.exists() and not partial.is_file()):
                raise ValueError('Unsafe partial file')
            candidates.append((partial,partial_stamp(partial)))
        removed=[]
        for partial,stamp in dict.fromkeys(candidates):
            if stamp is not None:
                if partial_stamp(partial)!=stamp: raise ValueError('Partial changed before reset')
                partial.unlink()
                removed.append(partial.name)
        return {'removed':removed}
