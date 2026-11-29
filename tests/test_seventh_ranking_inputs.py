from lab import core,rankings

def test_ranking_inputs_only_load_exact_completed_job_runs(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'rank.db')
    core.init()
    for jid,status in [('old','completed'),('paused','paused'),('new','completed')]:
        core.put('job',jid,{'id':jid,'status':status,'tasks':[{}]*501})
    for rid in ('old:0','old:500','new:0','new:500','paused:0','orphan:0','new:501'):
        core.put('run',rid,{'id':rid})
    core.put('attempt','new:0',{'id':'new:0'})
    pairs=list(core.ranking_inputs())
    assert [j['id'] for j,_ in pairs]==['new','old']
    assert [{r['id'] for r in rs} for _,rs in pairs]==[
        {'new:0','new:500'},{'old:0','old:500'}]

def test_stored_leaderboard_matches_full_reference(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'rank.db')
    core.init()
    for jid in ('one','two'):
        core.put('job',jid,{'id':jid,'status':'completed','tasks':[
            {'endpoint':'ep','model':'m','settings':{},'case':['math','q','1']}]})
        core.put('run',jid+':0',{'id':jid+':0','status':'success','verification':'verified',
            'hardware':{'cpu':'fixture','gpus':[]},'runtime':{'backend':'fixture','applied':{}},
            'category':'math','score':1,'generation_tps':3,'ttft_s':1})
    reference=rankings.leaderboard_data(core.rows('job'),core.rows('run'))
    assert reference
    assert rankings.stored_leaderboard()==reference

def test_ranking_snapshot_is_consistent(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'DB',tmp_path/'rank.db')
    core.init()
    for jid in ('old','new'):
        core.put('job',jid,{'id':jid,'status':'completed','tasks':[{}]})
        core.put('run',jid+':0',{'id':jid+':0','score':1})
    stream=core.ranking_inputs()
    try:
        assert next(stream)[0]['id']=='new'
        core.put('run','old:0',{'id':'old:0','score':0})
        assert next(stream)[1][0]['score']==1
    finally: stream.close()
