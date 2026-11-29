"""Foreground launcher with cooperative stop requests scoped to one data directory.

No process discovery, kill commands, HTTP shutdown endpoint or credentials.
The launcher polls a private SQLite control record and requests its own
Uvicorn server's graceful exit. Direct uvicorn launches remain Ctrl+C-only.
"""
import argparse
import os
import threading
import uuid
import uvicorn
from . import core

def stop_request():
    core.init()
    record=core.get('launcher','active')
    if not record or record.get('status')!='running':
        raise RuntimeError('No cooperative launcher registered in this data directory')
    try:
        proc=core.psutil.Process(record['pid'])
        if proc.create_time()!=record['create_time'] or not proc.is_running(): raise RuntimeError('Launcher is no longer running')
    except (KeyError,core.psutil.Error): raise RuntimeError('No live cooperative launcher verified')
    core.put('launcher-stop',record['generation'],{'generation':record['generation']})
    return record['generation']

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=('start','stop'))
    args=parser.parse_args()
    if args.action=='stop':
        try: stop_request()
        except RuntimeError as exc: parser.exit(1,str(exc)+'\n')
        print('Graceful shutdown requested; wait for the application to exit.')
        return
    # Only publish a generation after the actual lifespan has acquired
    # the data-directory lock, so a failed second launch cannot replace it.
    from .app import app
    from contextlib import asynccontextmanager
    original=app.router.lifespan_context
    generation=uuid.uuid4().hex
    finished=threading.Event()
    server=uvicorn.Server(uvicorn.Config(app,host='127.0.0.1',port=int(os.environ.get('LAB_PORT','8765'))))
    def watch():
        while not finished.wait(.25):
            try:
                requested=core.get('launcher-stop',generation)
            except core.sqlite3.OperationalError:
                continue
            if requested:
                server.should_exit=True
                return
    @asynccontextmanager
    async def lifespan(application):
        async with original(application):
            core.put('launcher','active',{'generation':generation,'status':'running','pid':os.getpid(),'create_time':core.psutil.Process(os.getpid()).create_time()})
            worker=threading.Thread(target=watch,daemon=True)
            worker.start()
            try: yield
            finally:
                finished.set()
                worker.join()
                core.put('launcher','active',{'generation':generation,'status':'stopped'})
    app.router.lifespan_context=lifespan
    try: server.run()
    finally: app.router.lifespan_context=original

if __name__=='__main__': main()
