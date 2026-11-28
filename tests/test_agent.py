import json
from unittest.mock import Mock
from lab.agent import agent_cases,run_agent
from lab.bench import strict_json,aggregate_tool_turns,tool_turn_complete

def execute(actions):
    case=next(agent_cases())[:3]
    infer=Mock(side_effect=[{'response':json.dumps(a),'tool_calls':[],'completion_tokens':10,'finish_reason':'stop'} for a in actions])
    result=run_agent({'type':'openai'},'fixture',case,{},lambda:False,infer,strict_json,aggregate_tool_turns,tool_turn_complete)
    return result,infer

def test_agent_full_sequence():
    r,infer=execute([{'tool':'lookup','key':'record_01_a'},{'tool':'lookup','key':'record_01_b'},{'tool':'add','a':13,'b':10},{'final':23}])
    assert r['score']==1 and r['interaction_turns']==4
    assert r['completion_tokens']==40
    assert len(r['tool_evidence']['steps'])==3
    assert infer.call_count==4

def test_agent_guess_does_not_pass():
    r,_=execute([{'final':23}])
    assert r['score']==0 and not r['tool_evidence']['executed']

def test_agent_rejects_unlisted_action():
    r,_=execute([{'tool':'shell','command':'ls'}])
    assert r['score']==0 and not r['tool_evidence']['executed']

def test_agent_rejects_wrong_operands():
    r,_=execute([{'tool':'lookup','key':'record_01_a'},{'tool':'lookup','key':'record_01_b'},{'tool':'add','a':12,'b':11}])
    assert r['score']==0 and len(r['tool_evidence']['steps'])==2
