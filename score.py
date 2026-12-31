"""Short original accompaniment phrases, synthesized locally at the hop cadence."""
from array import array
from collections import deque
from functools import lru_cache
from math import sin, exp, tau
import random

RATE=24000
# Two landings per harmony. Upper voices move in small steps between changes.
CHORDS=((38,53,57,60,64),(34,53,57,62,65),(41,53,57,60,67),(36,52,55,57,62),
        (31,50,53,57,58),(34,50,53,57,60),(33,52,55,60,64),(36,50,55,58,62))

def chord(step):
    return CHORDS[(step//2)%len(CHORDS)]

@lru_cache(128)
def sample(voice,note):
    """Cache short one-shots outside the playback callback."""
    rng=random.Random(311)
    f=tau*440*2**((note-69)/12)
    out=array('f')
    last=0.
    length={'wood':.38,'crystal':.56,'air':.91,'felt':.65,'bass':.49,'brush':.098,'kick':.26}[voice]
    for i in range(int(RATE*length)):
        t=i/RATE
        p=t*f
        if voice=='felt':
            v=sin(p+1.15*exp(-16*t)*sin(2.003*p))+.25*sin(p*1.005)+.09*sin(3.01*p)
            v*=exp(-6*t)
        elif voice=='wood':
            v=(sin(p+.38*exp(-100*t))+.48*sin(4.03*p)*exp(-34*t)
               +.19*sin(6.72*p)*exp(-65*t))*exp(-9*t)
        elif voice=='crystal':
            v=(sin(p)+.44*sin(2.71*p)*exp(-6*t)+.21*sin(4.19*p)*exp(-12*t))*exp(-5*t)
        elif voice=='air':
            breath=.055*sin(31*t)+.033*sin(19*t)
            v=(sin(p+breath)+.6*sin(.994*p-breath)+.36*sin(2.01*p+breath)
               +.16*sin(3*p+.1*sin(9*t)))*sin(3.14159*t/length)**2
        elif voice=='bass':
            v=(sin(p)+.32*sin(2*p)+.12*sin(3*p))*exp(-5*t)
        elif voice=='kick':
            v=sin(tau*(49*t+2.4*(1-exp(-42*t))))*exp(-16*t)
        else:
            noise=rng.uniform(-1,1)
            v=(noise-last)*exp(-38*t)
            last=noise
        out.append(v*min(1,t/(.009 if voice in ('felt','bass') else .002),(length-t)/.04))
    return out

def warm():
    for notes in CHORDS:
        sample('bass',notes[0])
        for n in notes[1:]:
            sample('felt',n+12)
        sample('air',notes[2])
        sample('air',notes[4])
    for n in (62,67,69,72,74,77,79,81):
        sample('wood',n-12)
        sample('crystal',n)
    sample('kick',0)
    sample('brush',0)

class Ensemble:
    def __init__(self):
        self.voices=deque(maxlen=32)
        self.beat=.54

    def strike(self,voice,note,gain,pan=0,delay=0):
        self.voices.append((sample(voice,note),-round(delay*RATE),gain*(1-pan),gain*(1+pan)))

    def strafe(self,n,side):
        # A woody lower note on the left, a bright inharmonic reply on the right.
        voice,pitch=('wood',n-12) if side<0 else ('crystal',n)
        self.strike(voice,pitch,.18,.54*side)
        self.strike(voice,pitch,.052,-.62*side,.375*self.beat)

    def landing(self,step,delta,streak,interval):
        if .32<interval<.85:
            self.beat=.7*self.beat+.3*interval
        notes=chord(step)
        self.strike('kick',0,.19 if step%2==0 else .12)
        self.strike('bass',notes[0],.22 if delta>=0 else .115)
        if delta<=0:
            return
        self.strike('air',notes[2],.095,-.66,.024)
        self.strike('air',notes[4],.082,.66,.071)
        # The downbeat follows real landings. Offbeats answer in alternating ears.
        pattern=((1,3,4),(2,4,3),(3,2,4),(4,3,2))[step%4]
        for j,index in enumerate(pattern[:min(streak,3)]):
            self.strike('felt',notes[index]+12,.105-.017*j,
                        (-1)**(j+step)*.43,self.beat*(.23,.52,.76)[j])
        if streak>=2:
            self.strike('brush',0,.055,.4*(-1)**step,self.beat*.5)
        if streak>=4:
            self.strike('brush',0,.028,-.35,self.beat*.78)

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

class Atmosphere:
    """Continuous stereo reverb bed independent of the short action envelopes."""
    def __init__(self):
        self.remaining=0
        self.phase=0
        self.level=self.wind_l=self.wind_r=0.
        self.gains={}
        self.noise=random.Random(73)
        self.target={}

    def touch(self,step,streak):
        notes=chord(max(0,step-1))
        # Keep a common D pedal under slowly crossfading upper voices.
        self.target={26:.047,38:.028,notes[1]:.036,notes[2]:.033,
                     notes[4]:.021+.005*min(3,streak)}
        self.remaining=5*RATE

    def mix(self,pcm,volume,duck):
        if not self.remaining or not volume:
            return pcm
        out=array('h',pcm)
        n=len(out)//2
        t=self.phase/RATE
        start=self.level
        goal=min(1,self.remaining/(3.4*RATE))*(.18 if duck else 1.)
        self.level+=(goal-self.level)*(.52 if duck else .045)
        left=[0.]*n
        right=[0.]*n
        for note in sorted(self.target.keys() | self.gains.keys()):
            prev=self.gains.get(note,0.)
            gain=prev+.034*(self.target.get(note,0.)-prev)
            if gain<.00008:
                self.gains.pop(note,None)
                continue
            self.gains[note]=gain
            f=tau*440*2**((note-69)/12)/RATE
            detune=.0004 if note<40 else .0022
            for i in range(n):
                p=(self.phase+i)*f
                a=prev+(gain-prev)*i/n
                left[i]+=a*sin(p*(1-detune))
                right[i]+=a*sin(p*(1+detune))
        breeze=.057+.023*sin(t*.87)
        for i in range(n):
            self.wind_l+=.085*(self.noise.uniform(-1,1)-self.wind_l)
            self.wind_r+=.085*(self.noise.uniform(-1,1)-self.wind_r)
            amp=volume*32767*(start+(self.level-start)*i/n)*min(1,(self.remaining-i)/RATE)
            out[2*i]=max(-32767,min(32767,out[2*i]+round(amp*(left[i]+breeze*self.wind_l))))
            out[2*i+1]=max(-32767,min(32767,out[2*i+1]+round(amp*(right[i]+breeze*self.wind_r))))
        self.phase+=n
        self.remaining=max(0,self.remaining-n)
        return out.tobytes()
