"""Read a bounded GGUF metadata prefix; never download entire weights.
GGUF v2/v3 little-endian scalar metadata only. Tensor payload is never read.
"""
import struct, io, re, math, time
import requests
from urllib.parse import urlparse
LIMIT=2*1024*1024
TYPES={0:'B',1:'b',2:'H',3:'h',4:'I',5:'i',6:'f',7:'?',10:'Q',11:'q',12:'d'}

def parse_prefix(data):
    f=io.BytesIO(data); output={}
    def read(n):
        if n<0 or n>LIMIT: raise ValueError('GGUF field too large')
        b=f.read(n)
        if len(b)!=n: raise EOFError('Metadata prefix exhausted')
        return b
    def unpack(fmt): return struct.unpack('<'+fmt,read(struct.calcsize('<'+fmt)))[0]
    def string(): return read(unpack('Q')).decode('utf-8')
    def value(t,keep):
        if t==7:
            b=unpack('B')
            if b not in (0,1): raise ValueError('Invalid GGUF boolean')
            return bool(b)
        if t in TYPES: return unpack(TYPES[t])
        if t==8: return string()
        if t==9:
            sub=unpack('I'); n=unpack('Q')
            if sub in TYPES:
                raw=read(n*struct.calcsize('<'+TYPES[sub]))
                if sub==7 and any(b not in (0,1) for b in raw): raise ValueError('Invalid GGUF boolean array')
                if sub in (6,12) and any(not math.isfinite(v) for (v,) in struct.iter_unpack('<'+TYPES[sub],raw)): raise ValueError('Nonfinite GGUF metadata array')
                return None
            if sub!=8 or n>LIMIT//8: raise ValueError('Unsupported array')
            for _ in range(n): string()
            return None
        raise ValueError('Unknown GGUF field')
    if read(4)!=b'GGUF' or unpack('I') not in (2,3): raise ValueError('Unsupported GGUF format')
    tensors=unpack('Q'); count=unpack('Q')
    if count>100000: raise ValueError('Too many metadata keys')
    complete=True
    seen=set()
    for _ in range(count):
        try:
            k=string()
            if k in seen: raise ValueError('Duplicate GGUF metadata key')
            seen.add(k)
            t=unpack('I'); v=value(t,True)
            if isinstance(v,float) and not math.isfinite(v): raise ValueError('Nonfinite GGUF metadata value')
            if v is not None and (k.startswith('general.') or re.search(r'\.(?:block_count|context_length|embedding_length|attention\.(?:head_count|head_count_kv|key_length|value_length|sliding_window)|rope\.dimension_count|expert_count|expert_used_count)$',k)):
                output[k]=v
        except EOFError: complete=False; break
    return output,complete

def read_remote(url):
    parsed=urlparse(url)
    if parsed.scheme!='https' or parsed.hostname!='huggingface.co' or '/resolve/' not in parsed.path: raise ValueError('Not a verified Hugging Face file URL')
    from .downloads import open_download
    # Retain existing connect/read timeouts; bound elapsed collection at read boundaries.
    deadline=time.monotonic()+60
    def checkpoint():
        if time.monotonic()>deadline: raise TimeoutError('GGUF metadata deadline exceeded')
        return False
    with open_download(url,{'Range':f'bytes=0-{LIMIT-1}','Accept-Encoding':'identity'},checkpoint) as r:
        r.raise_for_status()
        if r.status_code not in (200,206): raise ValueError('Unexpected metadata response')
        data=bytearray()
        while len(data)<LIMIT:
            checkpoint()
            chunk=r.raw.read(min(8192,LIMIT-len(data)))
            checkpoint()
            if not chunk: break
            data.extend(chunk)
    return parse_prefix(data)

def architecture(info):
    a=info.get('general.architecture')
    if not isinstance(a,str) or not a.strip(): a=None
    p=(a+'.') if a else ''
    return {'model_type':a,'num_hidden_layers':info.get(p+'block_count'),'num_attention_heads':info.get(p+'attention.head_count'),'num_key_value_heads':info.get(p+'attention.head_count_kv'),'hidden_size':info.get(p+'embedding_length'),'head_dim':info.get(p+'attention.key_length'),'value_head_dim':info.get(p+'attention.value_length'),'sliding_window':info.get(p+'attention.sliding_window'),'max_position_embeddings':info.get(p+'context_length')}
