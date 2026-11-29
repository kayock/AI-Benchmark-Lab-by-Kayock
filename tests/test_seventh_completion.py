import pytest
from lab import bench

@pytest.mark.parametrize('backend,reason,calls,native,ok',[
 ('openai','tool_calls',[{}],False,True),
 ('openai','stop',[{}],False,False),
 ('openai','tool_calls',[],False,False),
 ('ollama','stop',[{}],False,True),
 ('ollama','length',[{}],False,False),
 ('ollama','stop',[],False,True),
 ('lmstudio',None,[],True,True),
 ('lmstudio',None,[],False,False),
 ('lmstudio','content_filter',[],True,False),
 ('openai','function_call',[{}],False,False),
])
def test_completion_matches_response_kind(backend,reason,calls,native,ok):
    turn={'finish_reason':reason,'tool_calls':calls,'native_terminal':native,'completion_tokens':2}
    assert bench.completion_verified(turn,{'max_tokens':16},backend)==ok

def test_aggregate_retains_completion_evidence():
    turns=[{'tool_calls':[{'id':'a'}],'finish_reason':'tool_calls'}, {'tool_calls':[],'finish_reason':'stop'}]
    result=bench.aggregate_tool_turns(turns,1)
    assert result['turn_metrics'][0]['tool_calls']==turns[0]['tool_calls']
    assert result['turn_metrics'][1]['tool_calls']==[]
