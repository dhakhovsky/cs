"""Short original accompaniment phrases, synthesized locally at the hop cadence."""
from array import array
from collections import deque
from functools import lru_cache
from math import sin, exp, tau


RATE=24000
# Two landings per harmony. Upper voices move in small steps between changes.
CHORDS=((38,53,57,60,64),(34,53,57,62,65),(41,53,57,60,67),(36,52,55,57,62),
        (31,50,55,58,57),(34,50,53,57,60),(33,52,57,60,64),(36,52,55,60,62))

# Parallel D major. Keep the original contour and raise F, C and B-flat.
MAJOR=((38,54,57,61,64),(38,54,57,62,66),(38,54,57,61,66),(33,52,55,57,61),
       (31,50,55,59,62),(35,50,54,57,62),(33,52,57,61,64),(33,52,55,61,64))

def brighten(note):
    return note+int(note%12 in (5,0,10))

@lru_cache(32)
def rock_sample(voice,note):
    """Cache original amp, bass and drum sounds outside the playback loop."""
    from math import tanh
    from random import Random
    rng=Random(842+note)
    out=array('f')
    duration={'guitar':.56,'double':.56,'snare':.19,'hat':.074,'sub':.34}[voice]
    f=tau*440*2**((note-69)/12)
    low=cab=0.
    for i in range(round(duration*RATE)):
        t=i/RATE
        p=t*f
        if voice in ('guitar','double'):
            # Pick transient, string bend, a lightly detuned second take and amp saturation.
            p=p*(1.002 if voice=='double' else .998)+.47*(1-exp(-55*t))+.23*sin(34*t)*min(1,t/.24)
            string=sin(p)+.47*sin(2.001*p)*exp(-4*t)+.32*sin(3.003*p)+.14*sin(5.01*p)*exp(-9*t)
            pick=rng.uniform(-1,1)*exp(-160*t)
            cab+=.48*(tanh(2.8*(string+.55*pick)*exp(-2*t))-cab)
            low+=.06*(cab-low)
            v=(cab-.62*low)*exp(-1.6*t)
        elif voice=='sub':
            v=tanh(1.8*sin(p)+.39*sin(2.012*p)+.17*sin(3*p))*exp(-5*t)
        else:
            noise=rng.uniform(-1,1)
            low+=.68*(noise-low)
            if voice=='hat':
                v=(noise-low)*2.4*exp(-58*t)
            else:
                v=.68*sin(tau*(182*t+.82*(1-exp(-100*t))))*exp(-35*t)+1.45*(noise-.72*low)*exp(-22*t)
        out.append(v*min(1,t/.002,(duration-t)/.043))
    return out

def chord(step,major=False):
    return (MAJOR if major else CHORDS)[(step//2)%len(CHORDS)]

@lru_cache(128)
def sample(voice,note):
    """Cache short one-shots outside the playback callback."""
    f=tau*440*2**((note-69)/12)
    out=array('f')
    length={'silk':.42,'bass':.49,'kick':.26}[voice]
    for i in range(int(RATE*length)):
        t=i/RATE
        p=t*f
        if voice=='silk':
            v=(.74*sin(p)+.34*sin(1.006*p)+.24*sin(2*p)+.13*sin(3*p))*exp(-7*t)
        elif voice=='bass':
            v=(sin(p)+.32*sin(2*p)+.12*sin(3*p))*exp(-5*t)
        elif voice=='kick':
            v=sin(tau*(49*t+2.4*(1-exp(-42*t))))*exp(-16*t)
        out.append(v*min(1,t/(.009 if voice in ('silk','bass') else .002),(length-t)/.04))
    return out

def warm():
    for name in ('hat','snare'):
        rock_sample(name,0)
    for notes in CHORDS+MAJOR:
        rock_sample('sub',notes[0])
        sample('bass',notes[0])
        for n in notes[1:3]:
            sample('silk',n)
    sample('kick',0)

class Ensemble:
    def __init__(self):
        self.voices=deque(maxlen=32)
        self.beat=.54
        self.drums=deque(maxlen=32)

    def strike(self,voice,note,gain,pan=0,delay=0):
        render=rock_sample if voice in ("guitar","double") else sample
        self.voices.append((render(voice,note),-round(delay*RATE),gain*(1-pan),gain*(1+pan)))

    def strafe(self,n,side):
        self.strike('silk',n,.116,.48*side)
        self.strike('silk',n,.028,-.55*side,.18*self.beat)

    def takeoff(self,note,root,streak):
        if streak>=5:
            gain=min(.23,.14+.03*(streak-5))
            self.strike('guitar',note-12,gain,-.59)
            self.strike('double',note-12,gain,.59,.012)
        # Each jump supplies six sixteenth notes. No autonomous backing loop.
        self.drums=deque((v for v in self.drums if v[1]>=0),maxlen=32)
        if streak<7:
            return
        tick=max(.081,min(.097,self.beat/6))
        drive=min(1,.64+.12*(streak-7))
        for j in range(6):
            slot=((streak-7)*6+j)%16
            def hit(clip,gain,pan=0):
                self.drums.append((clip,-round(j*tick*RATE),gain*drive*(1-pan),gain*drive*(1+pan)))
            if slot in (0,10):
                hit(sample('kick',0),.31)
            if slot in (4,12):
                hit(rock_sample('snare',0),.29)
            if slot in (7,15):
                hit(rock_sample('snare',0),.076)
            if slot%2==0 or slot in (3,11):
                hit(rock_sample('hat',0),.115 if slot%4==2 else .07,.28 if slot%4 else -.25)
            if j==0 or slot==10:
                hit(rock_sample('sub',root),.175)

    def mix_drums(self,left,right):
        n=len(left)
        for _ in range(len(self.drums)):
            clip,pos,l,r=self.drums.popleft()
            for i in range(max(0,-pos),min(n,len(clip)-pos)):
                left[i]+=clip[pos+i]*l
                right[i]+=clip[pos+i]*r
            if pos+n<len(clip):
                self.drums.append((clip,pos+n,l,r))

    def landing(self,step,delta,streak,interval,major=False):
        if .32<interval<.85:
            self.beat=.7*self.beat+.3*interval
        notes=chord(step,major)
        if streak<7:
            self.strike('kick',0,.19 if step%2==0 else .12)
        self.strike('bass',notes[0],.155 if delta>=0 else .09)
    def mix(self,left,right):
        n=len(left)
        for _ in range(len(self.voices)):
            clip,pos,l,r=self.voices.popleft()
            for i in range(max(0,-pos),min(n,len(clip)-pos)):
                v=clip[pos+i]
                left[i]+=l*v
                right[i]+=r*v
            if pos+n<len(clip):
                self.voices.append((clip,pos+n,l,r))

