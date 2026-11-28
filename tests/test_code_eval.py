import pytest
from lab.code_eval import TASKS, evaluate, grade, coding_cases

@pytest.mark.parametrize('key',sorted(TASKS))
def test_reference_solution(key):
    assert grade(key,TASKS[key][1])[0]==1

def test_hidden_inputs():
    assert grade('absolute','x')[0]==0
    assert grade('ceil_div','x//y')[0]==0
    assert grade('parity','x%2')[0]==1
    assert grade('parity','x%2==1')[0]==0

@pytest.mark.parametrize('source',[
    "__import__('os')", "x.__class__", "open('file')",
    "[x for x in range(10)]", "2**1000000", "x[0]",
    "lambda: x", "True+1", "1000000000000*1000000000000",
    "'a'*1000000", "1//0", "unknown"
])
def test_unsupported_operations(source):
    with pytest.raises((ValueError,SyntaxError,ArithmeticError)):
        evaluate(source,{'x':1})

def test_size_limit():
    with pytest.raises(ValueError):
        evaluate('1+'*300+'1',{})

def test_prompts_do_not_include_reference_solution():
    for category,prompt,key,level in coding_cases():
        assert category=='coding_execution'
        assert TASKS[key.removeprefix('expression:')][1] not in prompt
