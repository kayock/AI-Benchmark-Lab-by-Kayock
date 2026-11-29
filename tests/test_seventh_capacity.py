import pytest
from pathlib import Path
from lab import core,upgrade

def test_invalid_sysfs_gpu_values(tmp_path,monkeypatch):
    root=tmp_path/'drm'
    d=root/'card0'/'device'
    d.mkdir(parents=True)
    for key,value in {'vendor':'0x1002','mem_info_vram_total':'1048576','mem_info_vram_used':'2097152','gpu_busy_percent':'101','mem_info_gtt_total':'-1'}.items():
        (d/key).write_text(value)
    glob=Path.glob
    monkeypatch.setattr(Path,'glob',lambda p,pattern:glob(root if str(p).replace(chr(92),'/')=='/sys/class/drm' else p,pattern))
    monkeypatch.setattr(core.platform,'system',lambda:'Linux')
    monkeypatch.setattr(core,'nvidia_snapshot',lambda:[])
    g=core.gpu_snapshot()[0]
    assert g['total_mib']==1
    assert g['used_mib'] is None and g['free_mib'] is None
    assert g['utilization'] is None and not g['shared_memory']
    (d/'mem_info_vram_total').write_text('-1')
    (d/'gpu_busy_percent').write_text('-1')
    g=core.gpu_snapshot()[0]
    assert g['total_mib'] is None and g['utilization'] is None

@pytest.mark.parametrize('invalid',[True,-1,'8192',0,None,8192.0])
def test_context_limit_uses_valid_architecture_fallback(invalid):
    m={'size':1024,'max_context':invalid,'architecture_config':{'max_position_embeddings':8192}}
    h={'ram_free':2**30,'gpus':[]}
    result=upgrade.estimate(m,h,4096,fallback=0)
    assert result['classification']=='CPU compatible'
    assert result['evidence']['model_max_context']==8192
    assert upgrade.estimate(m,h,16384,fallback=0)['classification']=='Insufficient resources'

@pytest.mark.parametrize('size',['bad',True,-1,None,[],float('nan')])
def test_invalid_catalog_sizes_do_not_break_sort(size):
    models=[{'id':'bad','size':size,'tags':42},{'id':'good','size':1024,'tags':['code']}]
    h={'ram_free':2**30,'gpus':[]}
    ranked=upgrade.ranked_recommendations(models,h,[],'coding',4096,'f16','gpu',0)
    assert [r['model']['id'] for r in ranked]==['good','bad']
    assert ranked[1]['classification']=='Compatibility unknown'

@pytest.mark.parametrize('free',[-1,True,'100',float('inf'),200])
def test_invalid_gpu_free_memory_is_not_capacity(free):
    h={'ram_free':0,'gpus':[{'id':'g','total_mib':100,'free_mib':free}]}
    r=upgrade.estimate({'size':1024},h,fallback=0)
    assert r['classification']=='Compatibility unknown'
    assert r['evidence']['per_gpu_free_bytes']==[]

@pytest.mark.parametrize('ram',[None,True,-1,'100',float('inf'),2**30+1])
def test_invalid_ram_cannot_qualify_model(ram):
    h={'ram_total':2**30,'ram_free':ram,'gpus':[]}
    r=upgrade.estimate({'size':1024},h,fallback=0)
    assert r['classification']=='Compatibility unknown'
