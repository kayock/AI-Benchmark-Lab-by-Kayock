from lab import core,upgrade

def test_same_revision_refresh_preserves_evidence(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'catalog.db')
    core.init()
    item={'id':'hf:org/model/file','source':'huggingface','revision':'a'*40,'files':[{'name':'file.gguf','sha256':'b'*64}],'architecture_config':{}}
    enriched={**item,'metadata_verified':'yes','architecture':'llama','architecture_config':{'num_hidden_layers':12},'download_evidence':{'verified':True},'local_present':True}
    core.put('model',item['id'],enriched)
    actual=upgrade.save_catalog(item)
    assert actual['architecture_config']==enriched['architecture_config']
    assert actual['download_evidence']=={'verified':True}
    assert actual['local_present'] is True
    changed=upgrade.save_catalog({**item,'revision':'c'*40})
    assert 'download_evidence' not in changed and 'metadata_verified' not in changed

def test_changed_file_manifest_does_not_reuse_evidence(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'catalog.db')
    core.init()
    item={'id':'m','source':'huggingface','revision':'a'*40,'files':[{'name':'x.gguf','sha256':'b'*64}]}
    core.put('model','m',{**item,'download_evidence':{'verified':True}})
    assert 'download_evidence' not in upgrade.save_catalog({**item,'files':[{'name':'x.gguf','sha256':'c'*64}]})

def test_ambiguous_amd_memory_not_counted_as_dedicated():
    assert core.gpu_memory_scope('0x1002',512*2**20,gtt_total=8*2**30)=='possibly-shared'
    assert core.gpu_memory_scope('0x1002',8*2**30,gtt_total=16*2**30)=='reported-vram'
    assert core.gpu_memory_scope('0x8086',None)=='unknown'
