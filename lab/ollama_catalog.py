"""Exact public Ollama registry lookup, derived from the recovered 0.7.0 source.
Registry metadata is publisher evidence, not a measured capability or local installation.
"""
import hashlib
import json
import re
import time
from .network import strict_metadata_json
from . import core

MAX_MANIFEST=1024*1024
MAX_CONFIG=65536

def read_bounded(response,limit,deadline=None):
    response.raise_for_status()
    if response.status_code!=200: raise ValueError('Unexpected registry response or redirect')
    def checkpoint():
        if deadline is not None and time.monotonic()>deadline: raise TimeoutError('Registry metadata deadline exceeded')
    checkpoint()
    data=bytearray()
    for chunk in response.iter_content(8192):
        checkpoint()
        data.extend(chunk)
        if len(data)>limit: raise ValueError('Registry response exceeds size limit')
    checkpoint()
    return bytes(data)

def lookup(tag):
    if not isinstance(tag,str) or not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{0,100}(?::[A-Za-z0-9_.-]{1,100})?',tag):
        raise ValueError('Enter a public library model name or exact name:tag')
    name,_,variant=tag.partition(':')
    variant=variant or 'latest'
    base=f'https://registry.ollama.ai/v2/library/{name}'
    deadline=time.monotonic()+30
    with core.requests.get(base+'/manifests/'+variant,headers={'Accept':'application/vnd.docker.distribution.manifest.v2+json'},stream=True,timeout=(10,20),allow_redirects=False) as response:
        raw=read_bounded(response,MAX_MANIFEST,deadline)
    manifest=strict_metadata_json(raw)
    if not isinstance(manifest,dict) or not isinstance(manifest.get('layers'),list):
        raise ValueError('Invalid registry manifest')
    layers=manifest['layers']
    if any(not isinstance(l,dict) for l in layers): raise ValueError('Invalid registry layer')
    weights=[l for l in layers if l.get('mediaType')=='application/vnd.ollama.image.model']
    if not weights or any(type(l.get('size')) is not int or l['size']<=0 or not re.fullmatch(r'sha256:[a-f0-9]{64}',str(l.get('digest',''))) for l in weights):
        raise ValueError('Registry did not report valid model weights')
    cfg=manifest.get('config') or {}
    meta={}
    if not isinstance(cfg,dict): raise ValueError('Invalid registry config')
    digest=cfg.get('digest','')
    if isinstance(digest,str) and re.fullmatch(r'sha256:[a-f0-9]{64}',digest) and type(cfg.get('size')) is int and 0<cfg['size']<=MAX_CONFIG:
        deadline=time.monotonic()+30
        with core.requests.get(base+'/blobs/'+digest,stream=True,timeout=(10,20),allow_redirects=False) as response:
            data=read_bounded(response,MAX_CONFIG,deadline)
        if len(data)!=cfg['size'] or hashlib.sha256(data).hexdigest()!=digest[7:]:
            raise ValueError('Registry config integrity mismatch')
        meta=strict_metadata_json(data)
        if not isinstance(meta,dict): raise ValueError('Invalid registry config')
    item=dict(id='ollama-public:'+name+':'+variant,name=name+':'+variant,source='ollama-library',
        size=sum(l['size'] for l in weights),architecture=meta.get('model_family'),
        parameters=None,parameter_label=meta.get('model_type'),quantization=meta.get('file_type'),
        license=None,tags=[],url=f'https://ollama.com/library/{name}:{variant}',verified=core.now(),
        installed=False,registry_manifest=manifest,registry_config=meta,
        revision=hashlib.sha256(raw).hexdigest(),identity_scope='registry manifest digest; weights not downloaded or verified')
    core.put('model',item['id'],item)
    return item
