from types import SimpleNamespace
from lab import core,bench

def test_dynamic_sampling_excludes_static_discovery(monkeypatch):
    monkeypatch.setattr(core.platform,'system',lambda:'Windows')
    monkeypatch.setattr(core.psutil,'virtual_memory',lambda:SimpleNamespace(total=100,available=30))
    monkeypatch.setattr(core.psutil,'cpu_percent',lambda:12)
    monkeypatch.setattr(core,'cpu_frequency_mhz',lambda:2300)
    calls=[]
    def command(args):
        calls.append(args)
        if args[0]=='powershell': raise AssertionError('Static discovery during sampling')
        assert 'pci.bus_id' in args[1] and 'clocks.current' in args[1]
        return '0,GPU-fixture,Fixture,100,50,50,40,60,30,0000:01:00.0,1000,2000,70,0x20'
    monkeypatch.setattr(core,'command',command)
    def forbidden(*args): raise AssertionError('Static discovery during sampling')
    monkeypatch.setattr(core.shutil,'disk_usage',forbidden)
    monkeypatch.setattr(core.shutil,'which',forbidden)
    monkeypatch.setattr(core.platform,'processor',forbidden)
    snap=core.hardware_sample()
    assert len(calls)==1
    assert snap['ram_free']==30 and snap['cpu_frequency_mhz']==2300
    assert snap['gpus'][0]['thermal_throttle_active'] is True
    summary=bench.summarize([snap])
    assert summary['peak_system_ram_used']==70
    assert summary['per_gpu']['GPU-fixture']['peak_graphics_clock_mhz']==1000

def test_worker_uses_dynamic_snapshot(monkeypatch):
    import threading
    stop=threading.Event()
    samples=[]
    calls=[]
    class Stop:
        def is_set(self): return stop.is_set()
        def wait(self,seconds): stop.set()
    def dynamic():
        calls.append(1)
        return {'ram_total':100,'ram_free':30,'cpu_percent':12,'cpu_frequency_mhz':2300,'gpus':[]}
    monkeypatch.setattr(bench,'hardware_sample',dynamic)
    monkeypatch.setattr(bench,'hardware',lambda: (_ for _ in ()).throw(AssertionError('Full inventory during sampling')))
    bench.sample(Stop(),samples)
    assert len(calls)==len(samples)==1
