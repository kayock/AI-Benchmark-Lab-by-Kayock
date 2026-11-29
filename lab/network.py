"""Backend transport: reject redirects; owned loopback bypasses proxies."""
import requests
import time
from contextlib import contextmanager
from urllib.parse import urlsplit

@contextmanager
def backend_request(ep,method,url,**kwargs):
    if ep.get('managed'):
        from .managed import require_owned
        require_owned(ep)
        target=urlsplit(url); registered=urlsplit(ep['url'])
        if target.scheme!='http' or target.hostname!='127.0.0.1' or target.port!=registered.port or target.username is not None or target.password is not None or target.fragment:
            raise ValueError('Managed request must target its owned loopback port')
        with requests.Session() as session:
            session.trust_env=False
            with session.request(method,url,allow_redirects=False,**kwargs) as response:
                check(response)
                yield response
    else:
        with getattr(requests,method.lower())(url,allow_redirects=False,**kwargs) as response:
            check(response)
            yield response

def check(response):
    if 300<=response.status_code<400:
        raise requests.HTTPError('Backend redirect refused',response=response)
    response.raise_for_status()

def bounded_lines(response,cancel=lambda:False,deadline=None,max_line=2_100_000):
    """Bound pending bytes before joining an event; check cancellation per chunk."""
    import time
    pending=bytearray()
    def checkpoint():
        if cancel(): raise InterruptedError('Cancelled')
        if deadline is not None and time.perf_counter()>deadline: raise TimeoutError('Inference deadline exceeded')
    # Test doubles without iter_content retain their existing line interface.
    if not isinstance(response,requests.Response) and not callable(getattr(response,'iter_content',None)):
        for line in response.iter_lines(chunk_size=1):
            checkpoint()
            if len(line)>max_line: raise ValueError('Stream event too large')
            yield line
        return
    # urllib3's chunked stream yields as soon as an HTTP chunk arrives, even
    # when the requested maximum is larger than that chunk. For non-chunked
    # responses a fixed-size read can wait for more bytes; preserve the
    # latency-safe fallback. Requests owns decoding and error translation.
    raw=getattr(response,'raw',None)
    chunk_size=8192 if getattr(raw,'chunked',False) is True else 1
    for chunk in response.iter_content(chunk_size=chunk_size):
        checkpoint()
        if not chunk: continue
        start=0
        while start<len(chunk):
            end=chunk.find(b'\n',start)
            if end<0: end=len(chunk)
            if len(pending)+end-start>max_line: raise ValueError('Stream event too large')
            pending.extend(chunk[start:end])
            if end<len(chunk):
                checkpoint()
                yield bytes(pending).rstrip(b'\r')
                pending.clear()
            start=end+1
    checkpoint()
    if pending: yield bytes(pending).rstrip(b'\r')

MAX_JSON_BYTES=8*1024*1024

def bounded_json(response,limit=MAX_JSON_BYTES,deadline=None):
    """Read at most the allowed decompressed bytes and reject ambiguous JSON."""
    # Legacy lightweight test doubles do not implement the requests body interface.
    if not isinstance(response,requests.Response):
        return response.json()
    def checkpoint():
        if deadline is not None and time.monotonic()>deadline: raise TimeoutError('Metadata response deadline exceeded')
    checkpoint()
    data=bytearray()
    for chunk in response.iter_content(8192):
        checkpoint()
        if len(data)+len(chunk)>limit: raise ValueError('JSON response exceeds size limit')
        data.extend(chunk)
    checkpoint()
    return strict_metadata_json(data)

def strict_metadata_json(data):
    import json,math
    def pairs(items):
        result={}
        for key,value in items:
            if key in result: raise ValueError('Duplicate JSON key')
            result[key]=value
        return result
    def constant(value): raise ValueError('Nonfinite JSON value')
    def number(value):
        result=float(value)
        if not math.isfinite(result): raise ValueError('Nonfinite JSON value')
        return result
    try:
        return json.loads(data,object_pairs_hook=pairs,parse_constant=constant,parse_float=number)
    except RecursionError as exc:
        raise ValueError('JSON nesting exceeds limit') from exc

def hf_json(url,params=None,timeout=25):
    from .downloads import open_download
    from urllib.parse import urlencode
    if params: url+='?'+urlencode(params)
    deadline=time.monotonic()+timeout
    def checkpoint():
        if time.monotonic()>deadline: raise TimeoutError('Metadata redirect deadline exceeded')
        return False
    with open_download(url,{'Accept':'application/json'},checkpoint,timeout=timeout) as response:
        check(response)
        return bounded_json(response,deadline=deadline)
