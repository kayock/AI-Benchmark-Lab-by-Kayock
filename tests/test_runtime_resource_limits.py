import io
import os
import pytest
from lab import managed,network

def test_log_drain_keeps_bounded_prefix(tmp_path):
    path=tmp_path/'runtime.log'
    stream=io.BytesIO(b'abcdefghij')
    managed.drain_log(stream,managed.open_runtime_log(path),limit=4)
    assert path.read_bytes()==b'abcd'
    assert stream.closed

def test_runtime_log_refuses_hardlink(tmp_path):
    original=tmp_path/'original'
    original.write_bytes(b'preserve')
    link=tmp_path/'link'
    try: os.link(original,link)
    except OSError: pytest.skip('Hardlinks unavailable')
    with pytest.raises(ValueError): managed.open_runtime_log(link)
    assert original.read_bytes()==b'preserve'

def test_stream_reader_does_not_wait_for_large_transport_buffer():
    class Stream:
        def iter_content(self,chunk_size):
            assert chunk_size==1
            yield b'data: first\n'
            raise AssertionError('Read beyond first complete event')
    lines=network.bounded_lines(Stream())
    assert next(lines)==b'data: first'
    lines.close()
