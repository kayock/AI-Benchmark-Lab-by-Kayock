import pytest
from lab.coding import TASKS,grade,compile_function,evaluate

@pytest.mark.parametrize('key',list(TASKS))
def test_reference_passes_hidden_inputs(key):
    assert grade(key,TASKS[key][1])[0]==1

@pytest.mark.parametrize('source',[
    'import os\ndef solve(xs): return 0',
    'def solve(xs): return open("secret")',
    'def solve(xs): return xs.__class__',
    'def solve(xs): return solve(xs)',
    'def solve(xs):\n    while True: pass',
    'def solve(xs):\n    for i in range(1000000000):\n        x=i\n    return 0',
    'def solve(xs): return 999999999999999999',
    'def solve(xs): return True',
])
def test_invalid_or_unsafe_source_fails(source):
    assert grade('sum_even',source)[0]==0

def test_constant_answer_does_not_pass():
    assert grade('weighted_sum','def solve(xs): return 0')[0]==0

def test_input_not_mutated():
    values={'xs':[1,2,3]}
    assert evaluate(compile_function(TASKS['sum_even'][1]),values)==2
    assert values=={'xs':[1,2,3]}
