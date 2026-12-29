"""Continuous phase, smoothed pitch and timbre for successive sampled hops."""
import ctypes as C
import math
import random
import threading
import time
from array import array
from collections import deque

RATE=24000
BLOCK=480

class Landings:
    def __init__(self):
        self.prev=self.start=None
        self.events=[]
    def add(self,s):
        if s and self.prev and s.t==self.prev.t:
            return
        p,self.prev=self.prev,s
        if not s or not p or not 0<s.t-p.t<=.1:
            self.start=None
            return
        rebound=not p.ground and p.vz<0 and s.vz>=120
        launch=not s.ground and (rebound or (p.ground and s.vz>0 and
                (s.vz>=120 or (p.buttons|s.buttons)&2)))
        if self.start and (s.ground or rebound):
            if .12<s.t-self.start.t<2:
                # A rebound can skip the ground frame. Use the last descent
                # speed rather than attributing ground losses to the air.
                end=p if rebound else s
                self.events.append(round(end.speed-self.start.speed,2))
            self.start=None
        if launch:
            self.start=s

class Synth:
    def __init__(self):
        self.phase=self.mod=self.tone=self.level=self.noise=0.
        self.random=random.Random(23)
        self.age=10.
        self.target=0.

    def change(self,delta):
        self.target=max(-1.,min(1.,delta/60))
        self.age=0.

    def block(self,volume):
        out=array('h')
        for _ in range(BLOCK):
            self.age+=1/RATE
            self.tone+=(self.target-self.tone)*.00095
            tone=self.tone
            attack=math.exp(-self.age*10)
            sustain=max(0.,min(1.,(1.06-self.age)/.38))
            desired=volume*sustain*(.23+.37*abs(self.target))*(.64+.36*attack)
            self.level+=(desired-self.level)*.004
            hz=290+205*tone+attack*48*self.target
            self.phase=(self.phase+math.tau*hz/RATE)%math.tau
            self.mod=(self.mod+math.tau*(4+29*max(-tone,0))/RATE)%math.tau
            self.noise=.8*self.noise+.2*self.random.uniform(-1,1)
            p=self.phase
            dark=max(0,-tone)
            bright=max(0,tone)
            voice=math.sin(p+dark*1.45*math.sin(self.mod)+.1*math.sin(self.mod))
            voice+=bright*(.42*math.sin(2*p)+.21*math.sin(4*p))
            voice+=dark*(.46*math.sin(3*p+self.mod)+.48*self.noise)
            voice+=attack*.27*self.noise
            out.append(round(32767*self.level*math.tanh(voice)))
        return out.tobytes()

class Header(C.Structure):
    _fields_=[('data',C.c_void_p),('length',C.c_uint32),('recorded',C.c_uint32),
              ('user',C.c_size_t),('flags',C.c_uint32),('loops',C.c_uint32),
              ('next',C.c_void_p),('reserved',C.c_size_t)]

class Audio:
    def __init__(self):
        self.pending=deque()
        self.volume=0.
        self.running=True
        self.thread=threading.Thread(target=self.stream,daemon=True)
        self.thread.start()

    def play(self,delta,volume):
        self.volume=volume
        if volume and self.running:
            self.pending.append(delta)

    def mute(self):
        self.volume=0
        self.pending.clear()

    def close(self):
        self.running=False
        self.thread.join(.5)

    def stream(self):
        import struct
        api=C.WinDLL('winmm')
        handle=C.c_void_p()
        fmt=C.create_string_buffer(struct.pack('<HHIIHHH',1,1,RATE,RATE*2,2,16,0))
        def check(code):
            if code:
                raise OSError('waveOut error '+str(code))
        try:
            check(api.waveOutOpen(C.byref(handle),-1,fmt,0,0,0))
            synth=Synth()
            buffers=[]
            for _ in range(3):
                buf=C.create_string_buffer(BLOCK*2)
                h=Header(C.addressof(buf),BLOCK*2)
                check(api.waveOutPrepareHeader(handle,C.byref(h),C.sizeof(h)))
                buffers.append((buf,h))
            while self.running:
                for buf,h in buffers:
                    if not self.running:
                        break
                    while h.flags&16 and self.running:
                        time.sleep(.002)
                    if self.pending and synth.age>=.13:
                        synth.change(self.pending.popleft())
                    if not self.volume:
                        synth.age=10
                    buf.raw=synth.block(self.volume) if synth.age<1.2 else bytes(BLOCK*2)
                    if self.running:
                        check(api.waveOutWrite(handle,C.byref(h),C.sizeof(h)))
        except OSError as error:
            self.running=False
            print('HUD audio unavailable:',error,flush=True)
        finally:
            if handle.value:
                api.waveOutReset(handle)
                for buf,h in buffers:
                    api.waveOutUnprepareHeader(handle,C.byref(h),C.sizeof(h))
                api.waveOutClose(handle)
