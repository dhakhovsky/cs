"""Short original accompaniment phrases, synthesized locally at the hop cadence."""
from array import array
from collections import deque
from functools import lru_cache
from math import sin, exp, tau


RATE=24000
# Two landings per harmony. Upper voices move in small steps between changes.
CHORDS=((38,53,57,60,64),(34,53,57,62,65),(41,53,57,60,67),(36,52,55,57,62),
        (31,50,53,57,58),(34,50,53,57,60),(33,52,55,60,64),(36,50,55,58,62))

def chord(step):
    return CHORDS[(step//2)%len(CHORDS)]

@lru_cache(128)
def sample(voice,note):
    """Cache short one-shots outside the playback callback."""
    f=tau*440*2**((note-69)/12)
    out=array('f')
    length={'wood':.38,'felt':.65,'bass':.49,'kick':.26}[voice]
    for i in range(int(RATE*length)):
        t=i/RATE
        p=t*f
        if voice=='felt':
            v=sin(p+.26*exp(-12*t)*sin(2.003*p))+.25*sin(p*1.005)+.09*sin(3.01*p)
            v*=exp(-6*t)
        elif voice=='wood':
            v=(sin(p+.38*exp(-100*t))+.48*sin(4.03*p)*exp(-34*t)
               +.19*sin(6.72*p)*exp(-65*t))*exp(-9*t)
        elif voice=='bass':
            v=(sin(p)+.32*sin(2*p)+.12*sin(3*p))*exp(-5*t)
        elif voice=='kick':
            v=sin(tau*(49*t+2.4*(1-exp(-42*t))))*exp(-16*t)
        out.append(v*min(1,t/(.009 if voice in ('felt','bass') else .002),(length-t)/.04))
    return out

def warm():
    for notes in CHORDS:
        sample('bass',notes[0])
        for n in notes[1:]:
            sample('felt',n)
    for n in (62,67,69,72,74,77,79,81):
        sample('wood',n-12)
        sample('felt',n-12)
    sample('kick',0)
    for notes in CHORDS:
        sample('wood',notes[1])

class Ensemble:
    def __init__(self):
        self.voices=deque(maxlen=32)
        self.beat=.54

    def strike(self,voice,note,gain,pan=0,delay=0):
        self.voices.append((sample(voice,note),-round(delay*RATE),gain*(1-pan),gain*(1+pan)))

    def strafe(self,n,side):
        # A woody lower note on the left, a muted piano reply on the right.
        voice,pitch=('wood',n-12) if side<0 else ('felt',n-12)
        self.strike(voice,pitch,.156,.41*side)
        self.strike(voice,pitch,.034,-.62*side,.375*self.beat)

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

