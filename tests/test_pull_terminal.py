import json
from contextlib import contextmanager
from unittest.mock import patch
from lab.app import pull_events

EP={'id':'o','type':'ollama','url':'http://localhost:11434'}

def run(lines):
    @contextmanager
    def transport(*args,**kwargs):
        class Response:
            def iter_lines(self,chunk_size=1): yield from lines
        yield Response()
    with patch('lab.network.backend_request',transport):
        return [json.loads(x) for x in pull_events(EP,'fixture')]

def test_pull_success_requires_backend_terminal():
    assert run([b'{"status":"pulling"}',b'{"status":"success"}'])[-1]=={'lab_terminal':'success'}
    assert run([b'{"status":"pulling"}'])[-1]['lab_terminal']=='error'

def test_pull_backend_error_and_invalid_event():
    assert run([b'{"error":"failed"}'])[-1]['lab_terminal']=='error'
    assert run([b'{"lab_terminal":"success"}'])[-1]['lab_terminal']=='error'
    assert run([b'invalid'])[-1]['lab_terminal']=='error'

def test_pull_event_size_is_bounded():
    assert run([b'x'*65537])[-1]['lab_terminal']=='error'
