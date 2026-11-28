"""A single application process owns a data directory; no stale PID assumptions."""
import os
from contextlib import contextmanager
from . import core

@contextmanager
def data_lock():
    path=core.ROOT/'application.lock'
    with open(path,'a+b') as f:
        f.seek(0,2)
        if f.tell()==0: f.write(b'\0'); f.flush()
        f.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as e: raise RuntimeError('Another AI Benchmark Lab process owns this data directory') from e
        try: yield
        finally:
            f.seek(0)
            if os.name=='nt': msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else: fcntl.flock(f.fileno(),fcntl.LOCK_UN)
