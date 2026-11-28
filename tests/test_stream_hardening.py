from unittest.mock import patch
import pytest
from lab import bench

class Reply:
    status_code=200
    def __init__(self,lines): self.lines=lines
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def raise_for_status(self): pass
    def iter_lines(self,**kwargs): yield from self.lines

EP={'type':'openai','url':'http://localhost/v1'}
@pytest.mark.parametrize('events',[
    [b'data: {"model":"wrong","choices":[{"delta":{"content":"4"}}]}'],
    [b'data: {"choices":[{"delta":{"tool_calls":[{"index":99}]}}]}'],
    [b'data: {"usage":{"completion_tokens":1e999}}'],
])
def test_bad_stream_rejected(events):
    with patch('lab.network.requests.post',return_value=Reply(events)):
        with pytest.raises(ValueError): bench.infer(EP,'correct','test',{},lambda:False)

def test_finish_without_terminal_rejected():
    events=[b'data: {"choices":[{"delta":{"content":"4"},"finish_reason":"stop"}]}']
    with patch('lab.network.requests.post',return_value=Reply(events)):
        with pytest.raises(RuntimeError,match='Incomplete'): bench.infer(EP,'correct','test',{},lambda:False)

def test_bounded_stream_rejects_before_reading_tail():
    from lab.network import bounded_lines
    class Chunks:
        def iter_content(self,chunk_size):
            yield b'a'*8
            yield b'b'*8
            raise AssertionError('Should reject before reading another chunk')
    with pytest.raises(ValueError,match='too large'):
        list(bounded_lines(Chunks(),max_line=12))

def test_bounded_stream_split_lines():
    from lab.network import bounded_lines
    class Chunks:
        def iter_content(self,chunk_size):
            yield b'one\r'
            yield b'\ntwo\n\nlast'
    assert list(bounded_lines(Chunks()))==[b'one',b'two',b'',b'last']
