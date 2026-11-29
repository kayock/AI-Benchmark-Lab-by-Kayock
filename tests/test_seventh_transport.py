"""Real HTTP framing tests: first event arrives while server remains open."""
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import pytest
import requests
from lab import network

@pytest.mark.parametrize('chunked',[True,False])
def test_first_event_before_server_finishes(chunked):
    release=threading.Event()
    first=b'data: first\n'
    second=b'data: second\n'
    class Handler(BaseHTTPRequestHandler):
        protocol_version='HTTP/1.1'
        def do_GET(self):
            self.send_response(200)
            if chunked: self.send_header('Transfer-Encoding','chunked')
            else: self.send_header('Content-Length',str(len(first)+len(second)))
            self.end_headers()
            def send(data):
                self.wfile.write((('%x\r\n'%len(data)).encode()+data+b'\r\n') if chunked else data)
                self.wfile.flush()
            try:
                send(first)
                if not release.wait(5): return
                send(second)
                if chunked: self.wfile.write(b'0\r\n\r\n'); self.wfile.flush()
            except OSError: pass
            finally: self.close_connection=True
        def log_message(self,*args): pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:
        with requests.get('http://127.0.0.1:%s'%server.server_port,stream=True,timeout=2) as response:
            lines=network.bounded_lines(response)
            assert next(lines)==b'data: first'
            release.set()
            assert list(lines)==[b'data: second']
    finally:
        release.set()
        server.shutdown()
        server.server_close()
        thread.join()

def test_chunked_transport_uses_bounded_larger_reads():
    class Raw: chunked=True
    class Stream:
        raw=Raw()
        def iter_content(self,chunk_size):
            assert 1<chunk_size<=8192
            yield b'a'*100+b'\n'
            yield b'b\n'
    assert list(network.bounded_lines(Stream()))==[b'a'*100,b'b']

def test_cancellation_between_lines_in_single_chunk():
    cancel=threading.Event()
    class Raw: chunked=True
    class Stream:
        raw=Raw()
        def iter_content(self,chunk_size): yield b'a\nb\n'
    lines=network.bounded_lines(Stream(),cancel.is_set)
    assert next(lines)==b'a'
    cancel.set()
    with pytest.raises(InterruptedError): next(lines)
