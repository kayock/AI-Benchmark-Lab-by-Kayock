"""Regression coverage for optional backend cache telemetry."""
import pytest
from lab.rankings import cache_class, leaderboard_data

@pytest.mark.parametrize("telemetry,expected", [
    ({}, "unknown"),
    ({"backend_stats": None, "usage": None}, "unknown"),
    ({"usage": {"prompt_tokens_details": None}}, "unknown"),
    ({"backend_stats": {"cache_n": None}, "usage": {"prompt_tokens_details": {"cached_tokens": 3}}}, "reused"),
    ({"backend_stats": {"cache_n": 0}, "usage": {"prompt_tokens_details": {"cached_tokens": 3}}}, "no-reuse"),
    ({"backend_stats": {"cache_n": "5"}}, "unknown"),
    ({"backend_stats": {"cache_n": -1}}, "unknown"),
    ({"backend_stats": {"cache_n": True}}, "unknown"),
    ({"backend_stats": {"cache_n": float("nan")}}, "unknown"),
])
def test_cache_class(telemetry, expected):
    assert cache_class(telemetry) == expected

def test_leaderboard_survives_null_telemetry():
    task = {"endpoint": "e", "model": "m", "settings": {}, "case": ["math", "2+2", "4"]}
    job = {"id": "j", "status": "completed", "tasks": [task]}
    run = {"id": "j:0", "status": "success", "verification": "verified",
           "hardware": {"cpu": "fixture", "gpus": []},
           "runtime": {"applied": {}, "backend": "ollama"}, "category": "math",
           "score": 1, "backend_stats": None, "usage": None}
    assert leaderboard_data([job], [run])[0]["cache_classes"] == ["unknown"]
