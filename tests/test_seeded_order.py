from lab.app import ordered_suite
from lab.rankings import builtin_coverage
from lab.suite import CASES_V2

def test_seeded_order_reproducible():
    s=CASES_V2
    assert ordered_suite(s,None,0)==list(s)
    assert ordered_suite(s,42,0)==ordered_suite(s,42,0)
    assert ordered_suite(s,42,0)!=ordered_suite(s,43,0)
    assert ordered_suite(s,42,0)!=ordered_suite(s,42,1)
    assert sorted(map(repr,ordered_suite(s,42,0)))==sorted(map(repr,s))

def test_seeded_coverage_requires_exact_order():
    s=ordered_suite(CASES_V2,42,0)
    tasks=[(i,{'case':c,'trial':0}) for i,c in enumerate(s)]
    assert builtin_coverage(tasks,'standard',1,42)
    assert not builtin_coverage(tasks,'standard',1,43)
    assert not builtin_coverage(tasks,'standard',1,True)
    assert not builtin_coverage(tasks[:-1],'standard',1,42)
