from lab import upgrade,rankings
from test_ranking_qualification import fixture

def test_missing_cache_denominator_unqualified():
    j,r=fixture()
    r[0]['backend_stats']={'cache_n':0}
    assert not rankings.leaderboard_data([j],r)[0]['ranking_eligible']

def test_optimization_cache_fractions_separate():
    j,r=fixture()
    a=rankings.leaderboard_data([j],r)[0]
    r[0]['backend_stats']={'cache_n':1,'prompt_n':9}
    b=rankings.leaderboard_data([j],r)[0]
    r[0]['backend_stats']={'cache_n':5,'prompt_n':5}
    c=rankings.leaderboard_data([j],r)[0]
    assert a['optimization_cohort']!=b['optimization_cohort']!=c['optimization_cohort']

def test_hardware_physical_cores_distinguished():
    assert upgrade.hardware_key({'cores':4,'threads':8})!=upgrade.hardware_key({'cores':8,'threads':8})

def test_inconsistent_attention_geometry():
    a={'num_hidden_layers':4,'num_attention_heads':8,'num_key_value_heads':3,'head_dim':64}
    assert upgrade.kv_bytes({'architecture_config':a},1024) is None

def test_malformed_catalog_nested_data():
    d={'sha':'a'*40,'config':True,'cardData':[],'safetensors':1,'siblings':[{'rfilename':'m.gguf','size':True,'lfs':'bad'}]}
    assert upgrade.group_shards('x/y',d)[0]['size'] is None
