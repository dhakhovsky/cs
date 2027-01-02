"""Continuous phase, smoothed pitch and timbre for successive sampled hops."""
import ctypes as C
import math
import threading
import time
from array import array
from harmony import Instrument, Session
from run_summary import Runs
from score import chord
from collections import deque

RATE=24000
BLOCK=480

class Landings:
    def __init__(self):
        self.prev=self.start=None
        self.events=[]
        self.cues=[]
        self.finished=None
        self.runs=Runs()
    def summary(self,now):
        return (self.finished or self.runs).view(now)
    def add(self,s):
        if s and self.prev and s.t==self.prev.t:
            return
        p,self.prev=self.prev,s
        if s:
            self.finished=None
        elif p and not self.runs.flying:
            self.finished=self.runs
        if not s or not p or not 0<s.t-p.t<=.1:
            self.start=None
            self.runs=Runs()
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
                # Runs.launch clears end on a new set. Subsequent hops
                # include the transition loss before the current takeoff.
                baseline=self.runs.end or self.start
                air=self.events[-1]
                net=round(end.speed-baseline.speed,2)
                self.runs.land(end,air,time.monotonic())
                # Keep real measurements for review and preserve negative warnings.
                if self.runs.issue:
                    air,net=min(air,0),min(net,0)
                self.cues.append((air,net))
            else:
                self.runs=Runs()
            self.start=None
        elif self.start:
            self.runs.sample(s,p)
        if launch:
            self.cues.append(None)  # Takeoff, including immediate rebounds
            self.runs.launch(p,s)
            self.start=s

class Synth:
    def __init__(self):
        self.phase=self.mod=self.tone=self.level=0.
        self.instrument=Instrument()
        self.age=10.
        self.target=0.
        self.cut_age=1.
        self.losses=0
        self.loss_strength=0.
        self.loss_hz=146.83

    def loss_sound(self):
        """Resolve a falling fifth into the last jump's harmony, widening on release."""
        t=self.age
        strength=self.loss_strength
        duration=.29+.13*strength
        if t>=duration:
            return 0.,0.
        # Integrate a smooth glide from the fifth to the root. The last half
        # sustains that root while a quieter octave underneath fades in.
        glide=.145+.055*strength
        u=min(1,t/glide)
        p=math.tau*self.loss_hz*(t+.5*glide*(u-u*u+u**3/3))
        env=min(1,t/.014)*min(1,(duration-t)/.19)**2
        warmth=.3+.7*u
        core=math.sin(p)+(.24+.25*strength)*warmth*math.sin(.5*p)
        core+=.22*(1-u)*math.sin(2*p)
        # Opposite detuning around a stable center keeps the cue audible in mono.
        spread=.28+9*t
        gain=env*(.245+.145*strength)
        side=.43*warmth*math.cos(p)*math.sin(spread)
        mid=core+.43*warmth*math.sin(p)*math.cos(spread)
        return gain*(mid-side),gain*(mid+side)

    def cut(self):
        self.cut_age=0.

    def warning(self):
        # Two short falling buzzer pulses with a gap. Duck the ongoing sweep.
        t=self.cut_age
        self.cut_age+=1/RATE
        if t>=.32:
            return 0.
        second=t>=.15
        t=t-.15 if second else t
        length=.17 if second else .105
        env=max(0.,min(1.,t/.006,(length-t)/.032))
        phase=math.tau*((510 if second else 880)*t-790*t*t)
        return env*math.tanh(2.2*math.sin(phase)+.45*math.sin(phase*3))

    def change(self,delta,net=None):
        if net is None:
            net=delta
        if self.age>1.6:
            self.instrument.streak=0
            self.losses=0
        self.losses=self.losses+1 if net<0 else 0
        self.loss_strength=min(1.,abs(net)/45+.15*max(0,self.losses-1))
        self.loss_hz=440*2**((chord(self.instrument.step,self.instrument.major)[0]+12-69)/12)
        self.instrument.landing(net,self.age)
        # Landing adds impact without advancing the tune.
        self.instrument.sparkle(False,delta)
        self.target=max(-1.,min(1.,delta/60))
        self.age=0.

    def block(self,volume,frames=BLOCK):
        out=array('h')
        space=self.instrument.space
        ringing=space.remaining>0
        for left,right in space.render(self.instrument.block(frames)):
            self.age+=1/RATE
            self.tone+=(self.target-self.tone)*.00095
            tone=self.tone
            attack=math.exp(-self.age*10)
            sustain=max(0.,min(1.,(1.06-self.age)/.38))
            desired=volume*sustain*(.23+.37*abs(self.target))*(.64+.36*attack)
            self.level+=(desired-self.level)*.004
            hz=146.832+min(0,tone)*55
            self.phase=(self.phase+math.tau*hz/RATE)%math.tau
            self.mod=(self.mod+math.tau*(4+29*max(-tone,0))/RATE)%math.tau
            p=self.phase
            dark=max(0,-tone)
            bright=max(0,tone)
            voice=math.sin(p+dark*1.45*math.sin(self.mod)+.1*math.sin(self.mod))
            voice+=bright*(.42*math.sin(2*p)+.21*math.sin(4*p))
            voice+=dark*(.46*math.sin(3*p+self.mod))
            # The evolving undercurrent recedes beneath the played chord.
            body=self.level*(.035+.10*dark)*voice
            if self.losses and self.age<.42:
                duck=min(1.,self.age/.014,(.42-self.age)/.16)
                loss_l,loss_r=self.loss_sound()
                left=left*(1-.33*duck)+loss_l/1.95
                right=right*(1-.33*duck)+loss_r/1.95
            scale=1.
            warning=0.
            if self.cut_age<.32:
                blend=min(1.,self.cut_age/.006,(.32-self.cut_age)/.025)
                scale-=.90*blend
                warning=volume*.58*self.warning()
            for channel in (left,right):
                sample=.60*math.tanh(volume*1.95*channel+body)
                out.append(round(32767*(scale*sample+warning)))
        if ringing and not space.remaining:
            self.instrument.space=type(space)()
        return out.tobytes()

class Header(C.Structure):
    _fields_=[('data',C.c_void_p),('length',C.c_uint32),('recorded',C.c_uint32),
              ('user',C.c_size_t),('flags',C.c_uint32),('loops',C.c_uint32),
              ('next',C.c_void_p),('reserved',C.c_size_t)]

class Audio:
    def __init__(self):
        self.pending=deque(maxlen=3)
        self.alerts=deque()
        self.gestures=deque(maxlen=6)
        self.volume=0.
        self.running=True
        self.thread=threading.Thread(target=self.stream,daemon=True)
        self.thread.start()

    def play(self,delta,volume):
        self.volume=volume
        if volume and self.running:
            self.pending.append(delta)

    def cut(self,volume):
        self.volume=volume
        if volume and self.running:
            self.alerts.append(True)

    def gesture(self,event,volume):
        self.volume=volume
        if self.running and volume:
            self.gestures.append(event)

    def mute(self):
        self.volume=0
        self.pending.clear()
        self.alerts.clear()
        self.gestures.clear()

    def close(self):
        self.running=False
        self.thread.join(.5)

    def stream(self):
        import struct
        from score import warm
        from harmony import warm_notes
        warm()
        warm_notes()
        self.pending.clear()
        self.gestures.clear()
        self.alerts.clear()
        api=C.WinDLL('winmm')
        handle=C.c_void_p()
        fmt=C.create_string_buffer(struct.pack('<HHIIHHH',1,2,RATE,RATE*4,4,16,0))
        def check(code):
            if code:
                raise OSError('waveOut error '+str(code))
        kernel=C.WinDLL('kernel32')
        kernel.CreateEventW.restype=C.c_void_p
        buffer_ready=C.c_void_p(kernel.CreateEventW(None,0,0,None))
        buffers=[]
        # Give only this playback thread Windows multimedia scheduling.
        task=None
        if hasattr(C,'windll'):
            try:
                av=C.WinDLL('avrt')
                av.AvSetMmThreadCharacteristicsW.restype=C.c_void_p
                task=C.c_void_p(av.AvSetMmThreadCharacteristicsW('Audio',C.byref(C.c_uint32())))
            except (AttributeError,OSError):
                task=None
        try:
            if not buffer_ready:
                raise OSError('Could not create audio completion event')
            check(api.waveOutOpen(C.byref(handle),-1,fmt,buffer_ready,0,0x50000))  # CALLBACK_EVENT
            synth=Synth()
            session=Session()
            frames=RATE//100  # 10 ms per stereo block
            for _ in range(4):
                buf=C.create_string_buffer(frames*4)
                h=Header(C.addressof(buf),frames*4)
                check(api.waveOutPrepareHeader(handle,C.byref(h),C.sizeof(h)))
                buffers.append((buf,h))
            last_warning=-10.
            while self.running:
                for buf,h in buffers:
                    if not self.running:
                        break
                    while h.flags&16 and self.running:
                        if kernel.WaitForSingleObject(buffer_ready,30)==-1:
                            raise OSError("Audio buffer wait failed")
                    try:
                        if self.alerts and synth.cut_age>=.38:
                            self.alerts.popleft()
                            synth.cut()
                        if self.pending:
                            cue=self.pending.popleft()
                            session.touch(synth.instrument,time.monotonic(),landing=cue is not None)
                            if cue=='input':
                                synth.instrument.streak=0
                                synth.instrument.sparkle(True)
                            elif cue is None:
                                synth.instrument.sparkle(True)
                            else:
                                synth.change(*cue)
                        if self.gestures:
                            event=self.gestures.popleft()
                            if isinstance(event,int):
                                synth.instrument.strafe(event)
                            else:
                                synth.instrument.gesture(event)
                    except IndexError:
                        pass  # The HUD muted and cleared queues between checks.
                    if not self.volume:
                        if synth.instrument.space.remaining:
                            synth.instrument=Instrument()
                            session.last=None
                        synth.age=10
                        synth.cut_age=1
                        synth.level=0
                    if synth.age<1.7 or synth.cut_age<.32 or synth.instrument.space.remaining:
                        pcm=synth.block(self.volume,frames)
                    else:
                        pcm=bytes(frames*4)
                    if all(slot.flags&1 for _,slot in buffers) and time.monotonic()-last_warning>5:
                        last_warning=time.monotonic()
                        print('HUD audio: all playback buffers drained',flush=True)
                    buf.raw=pcm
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
            if buffer_ready:
                kernel.CloseHandle(buffer_ready)
            if task:
                av.AvRevertMmThreadCharacteristics(task)
