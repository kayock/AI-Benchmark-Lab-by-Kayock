import json
import re
import pytest
from lab import agent,bench,coding,code_eval,suite

@pytest.mark.parametrize('source',[
    'x if x>=0 else (-x if x<0 else open("x"))',
    'x if x>=0 else (-x if x<0 else unknown)',
    'x if x>=0 else (-x if x<0 else 1.5)',
    'x if x>=0 else (-x if x<0 else 1<2<3)',
])
def test_unreachable_unsupported_expression_rejected(source):
    assert code_eval.grade('absolute',source)[0]==0

@pytest.mark.parametrize('source',[
    'def solve(xs):\n    len=3\n    return len(xs)',
    'def solve(xs):\n    range=3\n    return 0',
    'def solve(len): return 0',
    'def solve(xs):\n    for len in xs:\n        return len\n    return 0',
    'def solve(xs):\n    if 0:\n        return 1.5\n    return 0',
    'def solve(xs):\n    if 0:\n        a=b=1\n    return 0',
])
def test_function_rejects_unsupported_static_syntax(source):
    with pytest.raises(ValueError): coding.compile_function(source)

def test_generated_coding_keys():
    count=0
    for cat,prompt,expected in suite.CASES_V2:
        if cat!='coding': continue
        m=re.fullmatch(r'In Python 3, what is sum\(range\((\d+)\)\)\? Integer only\.',prompt)
        if m:
            n=int(m[1]); answer=n*(n-1)//2
        else:
            m=re.fullmatch(r'In Python 3, what is len\(set\(\[x % (\d+) for x in range\((\d+)\)\]\)\)\? Integer only\.',prompt)
            if m: answer=min(int(m[1]),int(m[2]))
            else:
                m=re.fullmatch(r'In Python 3, what is sum\(x\*x for x in range\((\d+)\) if x % 3 == 1\)\? Integer only\.',prompt)
                if not m: continue
                answer=sum(x*x for x in range(1,int(m[1]),3))
        assert int(expected)==answer
        count+=1
    assert count==30

def test_synthesis_references_on_independent_inputs():
    cases=[[],[-10,-8,-1],[-3,0,4,8],[2,2,2],list(range(-7,8))]
    for key,(_,reference,_,oracle) in coding.TASKS.items():
        fn=coding.compile_function(reference)
        for xs in cases:
            values={'xs':xs}
            if key=='count_above': values['threshold']=2
            if key=='sum_even': expected=sum(xs[ i ] for i in range(len(xs)) if xs[i]%2==0)
            elif key=='count_above': expected=len([x for x in xs if x>2])
            elif key=='weighted_sum': expected=sum(x*i for x,i in zip(xs,range(1,len(xs)+1)))
            else: expected=sorted(xs)[-1] if xs else 0
            assert oracle(**values)==expected
            assert coding.evaluate(fn,values)==expected

@pytest.mark.parametrize('case',list(agent.agent_cases()))
def test_agent_reference_sequence(case):
    i=int(re.search(r'record_(\d+)_a',case[1])[1])
    a,b=i*13,i*7+3
    actions=iter([{'tool':'lookup','key':f'record_{i:02d}_a'},
                  {'tool':'lookup','key':f'record_{i:02d}_b'},
                  {'tool':'add','a':a,'b':b},{'final':a+b}])
    def infer(*args): return {'response':json.dumps(next(actions)), 'tool_calls':[], 'finish_reason':'stop'}
    result=agent.run_agent({'type':'openai'},'m',case[:3],{},lambda:False,infer,bench.strict_json,bench.aggregate_tool_turns,bench.tool_turn_complete)
    assert int(case[2])==a+b and result['score']==1
    assert [s['result'] for s in result['tool_evidence']['steps']]==[a,b,a+b]
