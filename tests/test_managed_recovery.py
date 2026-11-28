from unittest.mock import Mock,patch
import pytest
from lab import core,managed

@pytest.fixture
def record(tmp_path,monkeypatch):
    monkeypatch.setattr(core,'ROOT',tmp_path)
    monkeypatch.setattr(core,'DB',tmp_path/'test.sqlite')
    monkeypatch.setattr(managed,'CHILD',None)
    monkeypatch.setattr(managed,'STATE',{})
    core.init()
    record={'pid':12345,'create_time':100.0,'generation':'prior','status':'ready','port':18081}
    core.put(managed.RECORD,'active',record)
    return record

def test_abandoned_child_never_signalled(record):
    proc=Mock()
    proc.create_time.return_value=100.0
    proc.is_running.return_value=True
    proc.status.return_value='sleeping'
    with patch('lab.core.psutil.Process',return_value=proc),patch('lab.managed.subprocess.Popen') as launch:
        assert managed.status()['prior_process']['status']=='abandoned'
        with pytest.raises(ValueError,match='Prior child remains alive'): managed.start(None,4096,0,18081)
        assert managed.stop()['prior_process']['status']=='abandoned'
        launch.assert_not_called()
        proc.terminate.assert_not_called()
        proc.kill.assert_not_called()

def test_reused_pid_not_treated_as_owned(record):
    proc=Mock()
    proc.create_time.return_value=101.0
    with patch('lab.core.psutil.Process',return_value=proc):
        assert managed.abandoned_record() is None
        assert core.get(managed.RECORD,'active')['status']=='exited'
        proc.terminate.assert_not_called()

def test_unverifiable_previous_process_blocks_launch(record):
    with patch('lab.core.psutil.Process',side_effect=core.psutil.AccessDenied(12345)):
        assert managed.abandoned_record()['status']=='unknown'
        with pytest.raises(ValueError,match='Cannot verify'): managed.start(None,4096,0,18081)
