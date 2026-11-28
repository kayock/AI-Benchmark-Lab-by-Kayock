from unittest.mock import patch
from lab import core,rankings
from lab.bench import aggregate_tool_turns

def test_legacy_catalog_delegates():
    with patch('lab.upgrade.discover_v2',return_value=[{'id':'pinned'}]) as discover:
        assert core.discover('test')==[{'id':'pinned'}]
        discover.assert_called_once_with('test')

def test_cache_fraction_llamacpp():
    assert rankings.cache_fraction({'backend_stats':{'cache_n':3,'prompt_n':9}})==0.25

def test_cache_fraction_openai():
    assert rankings.cache_fraction({'usage':{'prompt_tokens':12,'prompt_tokens_details':{'cached_tokens':3}}})==0.25

def test_cache_fraction_missing_or_inconsistent():
    assert rankings.cache_fraction({'backend_stats':{'cache_n':3}}) is None
    assert rankings.cache_fraction({'usage':{'prompt_tokens':2,'prompt_tokens_details':{'cached_tokens':3}}}) is None

def test_interaction_observed_characters():
    out=aggregate_tool_turns([{'observed_visible_chars':10},{'observed_visible_chars':20}],3)
    assert out['observed_visible_chars']==30
    assert out['observed_visible_chars_per_wall_s']==10
    assert aggregate_tool_turns([{'observed_visible_chars':10},{}],3)['observed_visible_chars_per_wall_s'] is None
