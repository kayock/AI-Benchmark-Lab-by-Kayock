import pytest
from lab.upgrade import kv_bytes

@pytest.mark.parametrize('key', ['num_key_value_heads','head_dim','value_head_dim'])
@pytest.mark.parametrize('bad', [0,False,'',-1])
def test_explicit_invalid_dimensions_are_not_defaulted(key,bad):
    config={'num_hidden_layers':2,'num_attention_heads':4,'hidden_size':64,key:bad}
    assert kv_bytes({'architecture_config':config},128) is None

def test_missing_dimensions_still_default():
    config={'num_hidden_layers':2,'num_attention_heads':4,'hidden_size':64}
    assert kv_bytes({'architecture_config':config},128)==65536

def test_boolean_hidden_dimension_is_not_integer():
    config={'num_hidden_layers':2,'num_attention_heads':1,'hidden_size':True}
    assert kv_bytes({'architecture_config':config},128) is None
