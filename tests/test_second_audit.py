from unittest.mock import patch
import pytest
from lab import adapters
from lab.rankings import interaction_cache_classes,builtin_coverage
from lab.suite import CASES_V2

def test_existing_lm_instance_not_owned():
    ep={'id':'lmstudio','type':'openai','url':'http://localhost/v1'}
    inventory={'models':[{'key':'m','loaded_instances':[]},{'key':'other','loaded_instances':[{'id':'existing','config':{}}]}]}
    with patch('lab.adapters.fetch',return_value=inventory),patch('lab.adapters.post',return_value={'instance_id':'existing'}),patch('lab.adapters.unload_owned_lm_instance') as unload:
        with pytest.raises(ValueError,match='pre-existing'): adapters.prepare(ep,'m',{'context':4096})
        unload.assert_not_called()

def test_all_agent_cache_turns_checked():
    assert interaction_cache_classes({'interaction_turns':2,'turn_metrics':[{'backend_stats':{'cache_n':0}},{}]})==['no-reuse','unknown']

def test_missing_trials_detected():
    cases=[next(c for c in CASES_V2 if c[0]==cat) for cat in ('math','coding','debugging','logic','instruction','context','tool_execution')]
    tasks=[(i,{'case':c,'trial':0}) for i,c in enumerate(cases)]
    assert builtin_coverage(tasks,'quick',1)
    assert not builtin_coverage(tasks,'quick',2)
