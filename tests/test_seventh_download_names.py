import pytest
from lab import core,downloads

@pytest.mark.parametrize('names',[
    ['a.gguf','a.GGUF'],
    ['folder/a.gguf','other/a.gguf'],
    ['A.gguf','a.gguf'],
    ['café.gguf','cafe\u0301.gguf'],
    ['CON.gguf'],['COM1.gguf'],['LPT².gguf'],
    ['a?.gguf'],['a:stream.gguf'],['a\\b.gguf'],
    ['../a.gguf'],['/a.gguf'],['a\x00.gguf'],
])
def test_manifest_rejected_before_download_or_reset(tmp_path,monkeypatch,names):
    monkeypatch.setattr(core,'ROOT',tmp_path)
    model={'id':'m','source':'huggingface','revision':'a'*40,'files':[{'name':n} for n in names]}
    with pytest.raises(ValueError,match='filename'):
        downloads.download_model(model)
    with pytest.raises(ValueError,match='filename'):
        downloads.reset_partials(model)
    assert not (tmp_path/'downloads').exists()

def test_valid_nested_catalog_names_flatten_consistently():
    assert downloads.destination_names([{'name':'folder/a-00001-of-00002.gguf'},{'name':'folder/a-00002-of-00002.gguf'}])==['a-00001-of-00002.gguf','a-00002-of-00002.gguf']
