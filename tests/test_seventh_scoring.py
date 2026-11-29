import pytest
from lab import bench,rankings
from test_ranking_qualification import fixture

@pytest.mark.parametrize('prompt,expected,answer,ok',[
    ('Return the word in lowercase.','violet','VIOLET',0),
    ('Return letters in uppercase.','LN','ln',0),
    ('Return letters in uppercase.','LN',' LN ',1),
    ('Return yes or no.','yes','YES',1),
])
def test_explicit_case_scoring(prompt,expected,answer,ok):
    assert bench.score(('instruction',prompt,expected),answer)[0]==ok

def turn(tokens=7,model='m',reason='stop'):
    return {'completion_tokens':tokens,'reported_model':model,'finish_reason':reason,'tool_calls':[{'id':'x'}] if reason=='tool_calls' else []}

def test_each_request_has_its_own_token_limit():
    record={**turn(14),'interaction_turns':2,'turn_metrics':[turn(reason='tool_calls'),turn()]}
    assert bench.interaction_verified(record,{'max_tokens':10},'ollama','m')
    record['turn_metrics'][0]['completion_tokens']=10
    assert not bench.interaction_verified(record,{'max_tokens':10},'ollama','m')

@pytest.mark.parametrize('model',[None,'wrong',''])
def test_missing_or_wrong_turn_identity_unqualified(model):
    record={**turn(14),'interaction_turns':2,'turn_metrics':[turn(model=model),turn()]}
    assert not bench.interaction_verified(record,{'max_tokens':10},'ollama','m')

def test_missing_single_request_identity_unqualified():
    assert not bench.interaction_verified(turn(model=None),{'max_tokens':10},'ollama','m')

def test_incomplete_turn_evidence_unqualified():
    record={**turn(),'interaction_turns':2,'turn_metrics':[turn()]}
    assert not bench.interaction_verified(record,{'max_tokens':10},'ollama','m')

def test_revisions_isolate_historical_cohorts():
    job,runs=fixture()
    old=rankings.leaderboard_data([job],runs)[0]
    for run in runs:
        run.update(measurement_revision=bench.MEASUREMENT_REVISION,scoring_revision=bench.SCORING_REVISION)
    new=rankings.leaderboard_data([job],runs)[0]
    assert old['cohort']!=new['cohort']
    assert old['optimization_cohort']!=new['optimization_cohort']
    assert new['scoring_revision']==bench.SCORING_REVISION
    del runs[0]['measurement_revision']
    assert rankings.leaderboard_data([job],runs)==[]
