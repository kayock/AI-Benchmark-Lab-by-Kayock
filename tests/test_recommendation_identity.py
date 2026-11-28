from unittest.mock import patch
from lab import upgrade,managed

def test_managed_recommendation_identity_matches_exact_content():
    digest='a'*64
    local={'id':'local:1','source':'local-gguf','name':'weights.gguf'}
    state={'running':True,'status':'ready','generation':'g','model_id':'local:1','exact_model_id':'runtime-model'}
    ep={'id':managed.ENDPOINT,'managed':True}
    with patch('lab.managed.status',return_value=state),patch('lab.upgrade.get',return_value=ep),patch('lab.managed.identity_for',return_value={'digest':digest,'digest_scheme':'sha256'}):
        enriched=upgrade.managed_recommendation_models([local])[0]
    group={'model':'runtime-model','endpoint':managed.ENDPOINT,'model_revision_evidence':{'digest':digest,'digest_scheme':'sha256'}}
    assert upgrade.recommendation_matches(enriched,group)
    assert not upgrade.recommendation_matches(enriched,{**group,'model':'other'})
    assert not upgrade.recommendation_matches(enriched,{**group,'model_revision_evidence':{'digest':digest,'digest_scheme':'gguf-shards-v1'}})
    assert 'recommendation_identity' not in local

def test_unverified_managed_identity_not_reused():
    local={'id':'local:1','source':'local-gguf'}
    state={'running':True,'status':'ready','generation':'g','model_id':'local:1','exact_model_id':'m'}
    with patch('lab.managed.status',return_value=state),patch('lab.upgrade.get',return_value={'id':managed.ENDPOINT,'managed':True}),patch('lab.managed.identity_for',side_effect=ValueError('changed')):
        assert upgrade.managed_recommendation_models([local])==[local]

def test_backend_digest_matching_remains_supported():
    d='sha256:'+'a'*64
    assert upgrade.recommendation_matches({'name':'m','endpoint':'e','digest':d},{'model':'m','endpoint':'e','model_revision_evidence':{'digest':d}})
