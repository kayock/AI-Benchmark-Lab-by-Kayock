import io
import requests
import pytest
from unittest.mock import patch
from lab.network import bounded_json,hf_json

def response(data):
    r=requests.Response()
    r.status_code=200
    r.raw=io.BytesIO(data)
    return r

def test_json_limit():
    with pytest.raises(ValueError,match='size limit'): bounded_json(response(b'["abcdef"]'),limit=5)

@pytest.mark.parametrize('data',[b'{"a":1,"a":2}',b'{"a":NaN}',b'{"a":1e999}'])
def test_invalid_json_values(data):
    with pytest.raises(ValueError): bounded_json(response(data))

def test_valid_json():
    assert bounded_json(response(b'{"models":[]}'))=={'models':[]}

def test_hf_redirect_rejected():
    r=response(b'')
    r.status_code=302
    r.headers['Location']='https://example.com/private'
    with patch('lab.core.requests.get',return_value=r) as get:
        with pytest.raises(ValueError,match='Untrusted'): hf_json('https://huggingface.co/api/models')
        assert get.call_count==1
