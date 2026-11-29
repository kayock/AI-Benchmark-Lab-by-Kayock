"""A single application process owns a data directory; no stale PID assumptions."""
import os
import stat
from contextlib import contextmanager
from . import core
from .file_identity import handle_stat,path_stat

def verify_lock(path,fd):
    opened=handle_stat(fd)
    named=path_stat(path)
    if path.is_symlink() or any(not stat.S_ISREG(i.st_mode) or i.st_nlink!=1 for i in (opened,named)) or (opened.st_dev,opened.st_ino)!=(named.st_dev,named.st_ino):
        raise RuntimeError('Unsafe application lock file')

@contextmanager
def data_lock():
    path=core.ROOT/'application.lock'
    if path.is_symlink(): raise RuntimeError('Unsafe application lock file')
    try:
        existing=path_stat(path)
        if not stat.S_ISREG(existing.st_mode) or existing.st_nlink!=1: raise RuntimeError('Unsafe application lock file')
    except FileNotFoundError: pass
    except (OSError,ValueError) as exc: raise RuntimeError('Unsafe application lock file') from exc
    try:
        fd=os.open(path,os.O_RDWR|os.O_CREAT|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0),0o600)
    except OSError as exc: raise RuntimeError('Cannot open application lock file') from exc
    with os.fdopen(fd,'r+b') as f:
        try: verify_lock(path,f.fileno())
        except (OSError,ValueError) as exc: raise RuntimeError('Unsafe application lock file') from exc
        f.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as e: raise RuntimeError('Another AI Benchmark Lab process owns this data directory') from e
        try:
            try: verify_lock(path,f.fileno())
            except (OSError,ValueError) as exc: raise RuntimeError('Unsafe application lock file') from exc
            f.seek(0,2)
            if f.tell()==0: f.write(b'\0'); f.flush()
            yield
        finally:
            f.seek(0)
            if os.name=='nt': msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else: fcntl.flock(f.fileno(),fcntl.LOCK_UN)
