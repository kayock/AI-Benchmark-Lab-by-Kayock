from unittest.mock import patch
import pytest
from lab import bench

@pytest.mark.parametrize('stats,usage',[
    ({'eval_count':-1},{}),({'eval_duration':-1},{}),({'predicted_n':True},{}),
    ({'tokens_per_second':False},{}),({}, {'completion_tokens':1.5}),
    ({},{'prompt_tokens':2,'completion_tokens':3,'total_tokens':4}),
    ({},{'prompt_tokens':2,'prompt_tokens_details':{'cached_tokens':3}}),
])
def test_invalid_measurements_rejected(stats,usage):
    with pytest.raises(ValueError): bench.validate_numeric_telemetry(stats,usage)

def test_missing_optional_metrics_not_invented():
    bench.validate_numeric_telemetry({}, {})
    bench.validate_numeric_telemetry({'eval_count':2,'eval_duration':100}, {'prompt_tokens':3,'completion_tokens':2,'total_tokens':5})

@pytest.mark.parametrize('reason',[None,'unknown','content_filter','length','max_tokens'])
def test_unrecognized_finish_not_verified(reason):
    assert not bench.completion_verified({'finish_reason':reason,'completion_tokens':2},{'max_tokens':16},'ollama')

def test_recognized_finish_still_requires_nontruncated():
    assert bench.completion_verified({'finish_reason':'stop','completion_tokens':2},{'max_tokens':16},'ollama')
    assert not bench.completion_verified({'finish_reason':'stop','completion_tokens':16},{'max_tokens':16},'ollama')
