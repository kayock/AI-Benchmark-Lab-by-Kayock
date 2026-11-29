"""Independent oracles for built-in benchmark keys, without executing model code."""
import itertools
import json
import math
import re
from collections import deque, OrderedDict
from fractions import Fraction
import pytest
from lab import bench, suite, code_eval

def case_with(fragment):
    matches=[c for c in suite.CASES_V2 if fragment in c[1]]
    assert len(matches)==1, fragment
    return matches[0]

def fifo():
    q=deque()
    for key in 'ABCADBE':
        if key not in q:
            if len(q)==3: q.popleft()
            q.append(key)
    return list(q)

def lru():
    q=OrderedDict()
    for key in 'ABCADBE':
        q[key]=None
        q.move_to_end(key)
        if len(q)>3: q.popitem(last=False)
    return list(q)

def mutable_default():
    def f(x, seen=[]):
        seen.append(x)
        return list(seen)
    return [f(2),f(5),f(2)]

def remove_while_iterating():
    xs=[2,4,6,7,8]
    for x in xs:
        if x%2==0: xs.remove(x)
    return xs

def feasible_order():
    times={'A':4,'B':3,'C':2}
    valid=[]
    for order in itertools.permutations(times):
        if order.index('B')>order.index('A'): continue
        if sum(times[x] for x in order[:order.index('C')+1])>=3: continue
        valid.append(list(order))
    assert len(valid)==1
    return valid[0]

@pytest.mark.parametrize('fragment,expected',[
 ('A tank is 3/5 full',Fraction(18)/(Fraction(3,5)-Fraction(3,10))),
 ('A fair coin is tossed four times',sum(sum(x)==2 for x in itertools.product((0,1),repeat=4))),
 ('x+y=19 and x-y=7',next(x*y for x in range(1,19) for y in range(1,19) if x+y==19 and x-y==7)),
 ('sum([n for n in range(1,9)',2+4+8),
 ('A FIFO cache holds',fifo()),
 ('An LRU cache holds',lru()),
 ('What is [f(2), f(5), f(2)]',mutable_default()),
 ('What does f([2,4,6,7,8])',remove_while_iterating()),
 ('Three jobs use one machine',feasible_order()),
 ('A shop has 36 units',36-36//3+7-4),
 ('A train travels 60 km',Fraction(150,1)/Fraction(120,60)),
 ('second and fourth letters','planet'[1].upper()+'planet'[3].upper()),
 ('Directed graph edges',min(2+6,7+2,2+1+2)),
 ('Stable sort records',[x[0] for x in sorted([('a',2),('b',1),('c',2),('d',1)],key=lambda x:x[1])]),
])
def test_curated_key(fragment,expected):
    case=case_with(fragment)
    answer=json.dumps(expected) if isinstance(expected,list) else str(expected)
    assert bench.score(case,answer)[0]==1

def test_generated_tool_keys():
    count=0
    for cat,prompt,expected in suite.CASES_V2:
        if cat!='tool_execution': continue
        nums=list(map(int,re.findall(r'\d+',prompt)))
        if 'multiply' in prompt: answer=math.prod(nums)
        elif 'subtract' in prompt: answer=nums[1]-nums[0]
        else: answer=sum(nums)
        assert int(expected)==answer
        count+=1
    assert count==48

def test_generated_math_keys():
    count=0
    for cat,prompt,expected in suite.CASES_V2:
        if cat!='math': continue
        if prompt.startswith('Compute '):
            a,b=map(int,re.findall(r'\d+',prompt)); answer=a*b
        elif prompt.startswith('Solve '):
            a,b,c=map(int,re.findall(r'\d+',prompt)); answer=Fraction(c-b,a)
        elif prompt.startswith('How many unordered pairs'):
            n=int(re.search(r'\d+',prompt)[0]); answer=math.comb(n,2)
        else: continue
        assert Fraction(expected)==answer
        count+=1
    assert count==30

def test_expression_reference_keys():
    oracles={'absolute':lambda v:abs(v['x']), 'maximum':lambda v:max(v.values()),
             'ceil_div':lambda v:math.ceil(Fraction(v['x'],v['y'])),
             'clamp':lambda v:min(v['hi'],max(v['lo'],v['x'])),
             'parity':lambda v:int(bool(v['x']&1))}
    assert set(oracles)==set(code_eval.TASKS)
    for key,(_,reference,inputs) in code_eval.TASKS.items():
        for values in inputs: assert code_eval.evaluate(reference,values)==oracles[key](values)

@pytest.mark.parametrize('case,wrong',[
 (('context','Remember code ABC123. Return the code.','ABC123'),'abc123'),
 (('debugging','Which exception class is raised?','TypeError'),'typeerror'),
 (('factual','What is the chemical symbol for oxygen?','O'),'o'),
])
def test_exact_identifiers(case,wrong):
    assert bench.score(case,wrong)[0]==0
    assert bench.score(case,case[2])[0]==1
