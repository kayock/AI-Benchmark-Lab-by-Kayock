from unittest.mock import patch
import pytest
from lab import adapters

EP={'id':'lmstudio','type':'openai','backend':'lmstudio','url':'http://127.0.0.1:1234/v1'}

def test_load_returning_other_model_instance_does_not_unload():
    initial={'models':[{'key':'wanted','loaded_instances':[]},{'key':'other','loaded_instances':[]}]}
    later={'models':[{'key':'wanted','loaded_instances':[]},{'key':'other','loaded_instances':[{'id':'new','config':{'context_length':4096}}]}]}
    with patch('lab.adapters.fetch',side_effect=[initial,later]),patch('lab.adapters.post',return_value={'instance_id':'new'}) as post:
        with pytest.raises(ValueError,match='ownership not verified'):
            adapters.prepare(EP,'wanted',{'context':4096})
        assert post.call_count==1

def test_cleanup_refuses_reassigned_instance():
    inventory={'models':[{'key':'other','loaded_instances':[{'id':'new'}]}]}
    with patch('lab.adapters.fetch',return_value=inventory),patch('lab.adapters.post') as post:
        with pytest.raises(ValueError,match='ownership'):
            adapters.unload_owned_lm_instance(EP,'new',{'new'},'wanted')
        post.assert_not_called()
