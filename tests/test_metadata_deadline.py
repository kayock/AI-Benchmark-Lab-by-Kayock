import io
import time
import requests
import pytest
from unittest.mock import patch
from lab.network import bounded_json,hf_json

def response(data):
    r=requests.Response()
    r.status_code=200
    r.raw=io.BytesIO(data)
    return r

def test_expired_metadata_deadline():
    with pytest.raises(TimeoutError,match='deadline'):
        bounded_json(response(b'{}'),deadline=time.monotonic()-1)

def test_deadline_checked_after_read():
    with patch('lab.network.time.monotonic',side_effect=[0,2]):
        with pytest.raises(TimeoutError,match='deadline'):
            bounded_json(response(b'{}'),deadline=1)

def test_metadata_valid_before_deadline():
    assert bounded_json(response(b'{"x":1}'),deadline=time.monotonic()+20)=={'x':1}

def test_hf_redirect_deadline_before_next_request():
    r=response(b'')
    r.status_code=302
    r.headers['Location']='https://huggingface.co/api/models/next'
    with patch('lab.network.time.monotonic',side_effect=[0,0,30]),patch('lab.core.requests.get',return_value=r) as get:
        with pytest.raises(TimeoutError,match='deadline'):
            hf_json('https://huggingface.co/api/models',timeout=25)
        assert get.call_count==1
