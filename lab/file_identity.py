"""Consistent Windows file identity from handles; POSIX stat elsewhere."""
import os

def handle_stat(fd):
    info=os.fstat(fd)
    if os.name!='nt': return info
    import ctypes
    from ctypes import wintypes as w
    from types import SimpleNamespace
    import msvcrt
    class FileInfo(ctypes.Structure):
        _fields_=[('attributes',w.DWORD),('creation',w.FILETIME),('access',w.FILETIME),('write',w.FILETIME),('volume',w.DWORD),('size_high',w.DWORD),('size_low',w.DWORD),('links',w.DWORD),('index_high',w.DWORD),('index_low',w.DWORD)]
    query=ctypes.WinDLL('kernel32',use_last_error=True).GetFileInformationByHandle
    query.argtypes=[w.HANDLE,ctypes.POINTER(FileInfo)]
    query.restype=w.BOOL
    data=FileInfo()
    if not query(msvcrt.get_osfhandle(fd),ctypes.byref(data)):
        raise ctypes.WinError(ctypes.get_last_error())
    def ns(value): return (((value.dwHighDateTime<<32)|value.dwLowDateTime)-116444736000000000)*100
    if data.attributes&0x400: raise ValueError('Reparse point refused')
    return SimpleNamespace(st_dev=data.volume,st_ino=(data.index_high<<32)|data.index_low,st_size=(data.size_high<<32)|data.size_low,st_mtime_ns=ns(data.write),st_ctime_ns=ns(data.creation),st_mode=info.st_mode,st_nlink=data.links)

def path_stat(path):
    if os.name!='nt': return path.lstat()
    if path.is_symlink(): raise ValueError('Symbolic link refused')
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_BINARY',0))
    try:
        info=handle_stat(fd)
        if path.is_symlink(): raise ValueError('Symbolic link refused')
        return info
    finally: os.close(fd)
