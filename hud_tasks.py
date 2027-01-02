"""Keep blocking I/O and Python synthesis out of the foreground input loop."""
import json
import multiprocessing as mp
import queue
import threading
import time
from types import SimpleNamespace

def _demo(requests,results):
    from goldsrc import LiveDemo
    from evolving import Landings
    parent=mp.parent_process()
    demo=LiveDemo()
    generation=None
    while parent.is_alive():
        try:
            request=requests.get(timeout=.25)
        except queue.Empty:
            continue
        if request is None:
            break
        epoch,folder,resumed=request
        if generation!=epoch:
            generation=epoch
            demo.pause()
            demo.resume=resumed
            # The input process may have started recording while we spawned.
            demo.since=min(demo.since,resumed)
            tracker=Landings()
        before=getattr(demo,'parser',None)
        try:
            report=demo.poll(folder,on_frame=tracker.add)
            parser=getattr(demo,'parser',None)
            snapshot=None if not parser else (parser.map_name,parser.camera,parser.viewport,parser.camera_at,parser.motion,parser.fov,parser.movement,parser.camera_t)
            results.put((epoch,demo.path,before is not parser,snapshot,report,tracker,None))
            # Queue serialization is asynchronous. Never mutate a queued snapshot.
            tracker=next_tracker(tracker)
        except Exception as exc:
            results.put((epoch,None,False,None,None,None,repr(exc)))
            generation=None

def next_tracker(tracker):
    # A single poll can update shared run summaries, so detach them as well.
    from copy import deepcopy
    clone=deepcopy(tracker)
    clone.cues=[]
    clone.events=[]
    return clone

def stop(worker,commands):
    try:
        commands.put_nowait(None)
    except queue.Full:
        pass
    worker.join(.6)
    if worker.is_alive():
        worker.terminate()
        worker.join(.3)
    commands.cancel_join_thread()
    commands.close()

class DemoTask:
    """One outstanding request. An epoch invalidates results on focus changes."""
    def __init__(self):
        self.requests=mp.Queue(1)
        self.results=mp.Queue(1)
        self.worker=mp.Process(target=_demo,args=(self.requests,self.results),daemon=True)
        self.worker.start()
        self.busy=False
        self.epoch=0
        self.pause()

    def pause(self):
        self.epoch+=1
        self.resumed=time.time()
        self.parser=self.path=None

    def tick(self,folder,now,due):
        if self.busy:
            try:
                result=self.results.get_nowait()
            except queue.Empty:
                return None
            self.busy=False
            epoch,path,changed,snapshot,report,tracker,error=result
            if epoch==self.epoch:
                if error:
                    raise RuntimeError(error)
                self.path=path
                if snapshot:
                    if changed or self.parser is None:
                        self.parser=SimpleNamespace()
                    (self.parser.map_name,self.parser.camera,self.parser.viewport,
                     self.parser.camera_at,self.parser.motion,self.parser.fov,self.parser.movement,self.parser.camera_t)=snapshot
                self.report=report
                return tracker
        if folder and now>=due:
            self.requests.put_nowait((self.epoch,folder,self.resumed))
            self.busy=True
        return None

    def poll(self,folder,on_frame=None):
        # The worker already delivered frames to its own Landings instance.
        return self.report

    def close(self):
        stop(self.worker,self.requests)
        self.results.close()

def _audio(commands,epoch):
    from evolving import Audio
    output=Audio()
    parent=mp.parent_process()
    generation=epoch.value
    try:
        while parent.is_alive():
            try:
                item=commands.get(timeout=.02)
            except queue.Empty:
                item=False
            if generation!=epoch.value:
                output.mute()
                generation=epoch.value
            if item is None:
                break
            if item is False:
                continue
            tag,at,method,args=item
            if tag!=generation or time.monotonic()-at>.35:
                continue
            if method=='volume':
                output.volume=args[0]
            else:
                getattr(output,method)(*args)
    finally:
        output.close()

class AudioTask:
    def __init__(self):
        self.commands=mp.Queue(48)
        self.epoch=mp.RawValue('I',0)
        self.worker=mp.Process(target=_audio,args=(self.commands,self.epoch),daemon=True)
        self.worker.start()

    def send(self,method,*args):
        try:
            self.commands.put_nowait((self.epoch.value,time.monotonic(),method,args))
        except queue.Full:
            pass

    def play(self,cue,volume):
        self.send('play',cue,volume)

    def gesture(self,event,volume):
        self.send('gesture',event,volume)

    def cut(self,volume):
        self.send('cut',volume)

    def mute(self):
        self.epoch.value+=1

    def close(self):
        self.mute()
        stop(self.worker,self.commands)

class LogTask:
    def __init__(self):
        self.rows=queue.Queue(64)
        self.thread=threading.Thread(target=self.write,daemon=True)
        self.thread.start()

    def write(self):
        for row in iter(self.rows.get,None):
            print('HUD:'+json.dumps(row,separators=(',',':')),flush=True)

    def close(self):
        try:
            self.rows.put(None,timeout=.1)
        except queue.Full:
            return
        self.thread.join(.3)
