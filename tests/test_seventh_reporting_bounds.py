import pytest
from lab import rankings,upgrade

@pytest.mark.parametrize('mode',['quick','standard','extended'])
def test_advertised_trial_count_does_not_allocate_range(mode):
    assert not rankings.builtin_coverage([(0,{'trial':0,'case':['math','fixture','1']})],mode,trials=10**100)

def test_sparse_trial_indices_rejected_without_range_allocation():
    assert not rankings.builtin_coverage([(0,{'trial':10**100,'case':['math','fixture','1']})],'standard')

def test_quick_suite_coverage_is_unchanged():
    from lab.suite import CASES_V2
    cases=[next(c for c in CASES_V2 if c[0]==cat) for cat in ('math','coding','debugging','logic','instruction','context','tool_execution')]
    tasks=[(i,{'trial':0,'case':case}) for i,case in enumerate(cases)]
    assert rankings.builtin_coverage(tasks,'quick',trials=1)
    assert not rankings.builtin_coverage(tasks,'quick',trials=2)

def test_recommendations_compute_host_key_once(monkeypatch):
    calls=[]
    monkeypatch.setattr(upgrade,'hardware_key',lambda h: calls.append(h) or 'host')
    monkeypatch.setattr(rankings,'leaderboard_data',lambda jobs,runs:[
        {'ranking_eligible':True,'hardware':'other'} for _ in range(100)])
    assert upgrade.ranked_recommendations([],{},[],'coding',4096,'f16','gpu',None,jobs=[{}])==[]
    assert calls==[{}]
