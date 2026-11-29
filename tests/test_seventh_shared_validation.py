import pytest
from lab import bench,network,adapters,rankings,validation

@pytest.mark.parametrize('data',['{"a":1,"a":2}','{"x":NaN}','{"x":1e999}','{"x":-Infinity}','{"x":{"y":1,"y":2}}','['*2000+'0'+']'*2000])
def test_strict_json_rejection_consistency(data):
    for parse in (bench.strict_json,network.strict_metadata_json):
        with pytest.raises(ValueError): parse(data)

@pytest.mark.parametrize('data',['{"x":[true,1,1.5,null]}',b'{"x":1}'])
def test_strict_json_valid_inputs(data):
    assert bench.strict_json(data)==network.strict_metadata_json(data)==validation.strict_json(data)

@pytest.mark.parametrize('digest,valid',[
    ('a'*64,True),('sha256:'+'A'*64,True),('a'*63,False),
    ('sha256:'+'g'*64,False),('a'*64+'\n',False),(None,False),
    (True,False),('SHA256:'+'a'*64,False),
])
def test_digest_validation_consistency(digest,valid):
    assert adapters.valid_ollama_digest(digest) is valid
    assert rankings.strong_digest(digest) is valid

def test_compatibility_names_share_implementation():
    assert bench.strict_json is network.strict_metadata_json is validation.strict_json
    assert adapters.valid_ollama_digest is rankings.strong_digest is validation.valid_sha256_digest

def test_explicit_json_depth_boundary():
    limit=validation.MAX_JSON_DEPTH
    for parse in (bench.strict_json,network.strict_metadata_json):
        assert isinstance(parse('['*limit+'0'+']'*limit),list)
        with pytest.raises(ValueError,match='nesting'):
            parse('['*(limit+1)+'0'+']'*(limit+1))
        assert isinstance(parse('{"x":'*limit+'null'+'}'*limit),dict)
        with pytest.raises(ValueError,match='nesting'):
            parse('{"x":'*(limit+1)+'null'+'}'*(limit+1))

def test_wide_json_and_brackets_in_strings():
    assert validation.strict_json('["'+('['*2000)+'"]')==['['*2000]
    assert validation.strict_json('['+','.join(['0']*10000)+']')==[0]*10000
