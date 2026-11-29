from lab import core,local_models

def test_absence_reconciliation_preserves_unrelated_and_malformed_records(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'catalog.db')
    core.init()
    root=tmp_path/'models'
    root.mkdir()
    missing={'id':'missing','source':'local-gguf','local_directory':str(root),'local_present':True}
    other={'id':'other','source':'local-gguf','local_directory':str(tmp_path/'other'),'local_present':True}
    remote={'id':'remote','source':'huggingface','local_present':True,'local_directory':str(root)}
    for item in (missing,other,remote): core.put('model',item['id'],item)
    with core.transaction() as c:
        c.execute('INSERT INTO records VALUES(?,?,?)',('model','legacy','{invalid'))
    local_models.publish_scan(root,[],True)
    assert core.get('model','missing')['local_present'] is False
    assert core.get('model','other')==other
    assert core.get('model','remote')==remote
    with core.transaction() as c:
        assert c.execute("SELECT body FROM records WHERE kind='model' AND id='legacy'").fetchone()[0]=='{invalid'

def test_reconciliation_does_not_decode_remote_catalog(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'catalog.db')
    core.init()
    root=tmp_path/'models'
    root.mkdir()
    for i in range(100):
        core.put('model',str(i),{'source':'huggingface','payload':'x'*4096})
    core.put('model','missing',{'source':'local-gguf','local_directory':str(root),'local_present':True})
    decoded=[]
    original=local_models.json.loads
    def observe(value):
        decoded.append(value)
        return original(value)
    with monkeypatch.context() as m:
        m.setattr(local_models.json,'loads',observe)
        local_models.publish_scan(root,[],True)
    assert len(decoded)==1
    assert core.get('model','missing')['local_present'] is False
