import pytest
from lab import upgrade

def detail(names,size=10):
    return {'sha':'a'*40,'siblings':[{'rfilename':n,'size':size} for n in names]}

@pytest.mark.parametrize('names',[
    ['m-00000-of-00001.gguf'],
    ['m-00001-of-00000.gguf'],
    ['m-00001-of-99999.gguf'],
    ['m-00001-of-00002.gguf','m-00001-of-00002.gguf'],
    ['m-00001-of-00002.gguf','m-00002-of-00003.gguf'],
    ['m.gguf','m-00001-of-00001.gguf'],
])
def test_invalid_shard_sets_cannot_qualify(names):
    item=upgrade.group_shards('org/model',detail(names))[0]
    assert item['incomplete_shards']
    assert item['size'] is None and item['download_url'] is None

def test_complete_shards_order_and_total():
    item=upgrade.group_shards('org/model',detail(['m-00002-of-00002.gguf','m-00001-of-00002.gguf']))[0]
    assert not item['incomplete_shards'] and item['size']==20
    assert item['files'][0]['name']=='m-00001-of-00002.gguf'

def test_combined_size_overflow_is_unknown():
    item=upgrade.group_shards('org/model',detail(['m-00001-of-00002.gguf','m-00002-of-00002.gguf'],2**63-1))[0]
    assert item['size'] is None and not item['incomplete_shards']

@pytest.mark.parametrize('siblings',[None,[42],[{'rfilename':1}],[{'rfilename':'x'}]*20001])
def test_invalid_or_oversized_listing(siblings):
    with pytest.raises(ValueError):
        upgrade.group_shards('org/model',{'siblings':siblings})

def test_discovery_skips_oversized_repository(monkeypatch):
    from lab import network
    responses=iter([[{'id':'org/bad'},{'id':'org/good'}],{'sha':'a'*40,'siblings':[{'rfilename':'x'}]*20001},detail(['m.gguf'])])
    monkeypatch.setattr(network,'hf_json',lambda *a,**k:next(responses))
    monkeypatch.setattr(upgrade,'save_catalog',lambda item:item)
    result=upgrade.discover_v2('test')
    assert [m['id'] for m in result]==['hf:org/good/m.gguf']
