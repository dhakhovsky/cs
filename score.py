"""Short original accompaniment phrases, synthesized locally at the hop cadence."""
from array import array
from collections import deque
from functools import lru_cache
from math import sin, exp, tau


RATE=24000
# Two landings per harmony. Upper voices move in small steps between changes.
CHORDS=((38,53,57,60,64),(34,53,57,62,65),(41,53,57,60,67),(36,52,55,57,62),
        (31,50,55,58,57),(34,50,53,57,60),(33,52,57,60,64),(36,52,55,60,62))

def chord(step):
    return CHORDS[(step//2)%len(CHORDS)]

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
    for notes in CHORDS:
        sample('bass',notes[0])
        for n in notes[1:3]:
            sample('silk',n)
    sample('kick',0)

class Ensemble:
    def __init__(self):
        self.voices=deque(maxlen=32)
        self.beat=.54

    def strike(self,voice,note,gain,pan=0,delay=0):
        self.voices.append((sample(voice,note),-round(delay*RATE),gain*(1-pan),gain*(1+pan)))

    def strafe(self,n,side):
        self.strike('silk',n,.116,.48*side)
        self.strike('silk',n,.028,-.55*side,.18*self.beat)

    def landing(self,step,delta,streak,interval):
        if .32<interval<.85:
            self.beat=.7*self.beat+.3*interval
        notes=chord(step)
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

