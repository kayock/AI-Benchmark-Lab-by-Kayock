"""Backend transport: reject redirects; owned loopback bypasses proxies."""
import requests
from contextlib import contextmanager
from urllib.parse import urlsplit

@contextmanager
def backend_request(ep,method,url,**kwargs):
    if ep.get('managed'):
        from .managed import require_owned
        require_owned(ep)
        if urlsplit(url).hostname!='127.0.0.1': raise ValueError('Managed request must target loopback')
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
