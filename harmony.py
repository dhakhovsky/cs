"""Movement-driven instrumental voices. Each motion advances an original phrase."""
from collections import deque
from functools import lru_cache
from array import array
import math
import random

from score import chord as voicing, Ensemble
PHRASE=(69,72,77,74, 67,69,74,72, 77,81,79,72, 74,69,67,62)
THEMES=(
    PHRASE,
    (77,74,69,67, 72,67,62,69, 74,77,72,69, 67,72,74,62),
    (62,69,67,74, 72,77,69,81, 77,72,79,74, 69,67,72,74),
    (81,77,79,72, 74,69,77,67, 69,74,62,67, 72,69,74,77),
)

class Session:
    """A shuffled bag of themes with three related entrances per theme."""
    def __init__(self,rng=None):
        self.rng=rng or random.Random()
        self.bag=[]
        self.theme=None
        self.take=0
        self.last=None
        self.played=False

    def touch(self,player,now,landing=False):
        if self.last is None or now-self.last>1.6:
            if self.played:
                self.take+=1
            if self.theme is None or self.take>=3:
                if not self.bag:
                    self.bag=list(range(len(THEMES)))
                    self.rng.shuffle(self.bag)
                    if self.bag[-1]==self.theme:
                        self.bag.reverse()
                self.theme=self.bag.pop()
                self.take=0
            self.played=False
            player.melody=THEMES[self.theme]
            player.cursor=(0,4,8)[self.take]
            player.step=((0,6,8,12)[self.theme]+(0,2,4)[self.take])%16
            player.streak=0
        self.played |= landing
        self.last=now

RATE=24000
SIZE=4096
SINE=tuple(math.sin(math.tau*i/SIZE) for i in range(SIZE))

class Gesture:
    def __init__(self):
        self.key=0
        self.at=-10
        self.waiting=False
        self.missed=False
        self.index=0
        self.last=-10
    def update(self,t,k,m):
        if k!=self.key:
            self.key=k
            self.at=t
            self.waiting=k in (-1,1)
            self.missed=False
        if not self.waiting:
            return
        if t-self.at>.32:
            self.waiting=False
            return
        if m==k:
            if t-self.last>1.6:
                self.index=0
            self.last=t
            self.waiting=False
            self.index=(self.index+1)%len(PHRASE)
            return (k,True,(self.index-1)%len(PHRASE))
        if not self.missed and t-self.at>=.055 and m==-k:
            self.missed=True
            return (k,False,self.index)

@lru_cache(256)
def plucked(f,length,timbre):
    clip=array('f')
    for t in range(length):
        p=int(f*t)
        tail=1-t/length
        clip.append(min(1,t/110)*tail**3*(SINE[p&4095]+timbre*tail*SINE[(2*p)&4095]
                                          +.09*SINE[(3*p)&4095]))
    return clip

@lru_cache(12)
def bounce(lift,stage):
    """A compressed spring releases into a rising synth, then lands on rubber."""
    power=stage/5
    duration=.31 if lift else .16
    wave=array('f')
    phase=0.
    for i in range(round(duration*RATE)):
        t=i/RATE
        u=t/duration
        # A quick downward snap makes the launch feel physical before it opens up.
        hz=(94+210*math.exp(-t/.009)+(340+135*power)*(1-math.exp(-t/.115))
            if lift else 68+186*math.exp(-t/.022))
        phase+=math.tau*hz/RATE
        bend=(1.6+.75*power)*math.exp(-t/.052)*math.sin(2*phase)
        core=math.sin(phase+bend)
        if lift:
            bloom=math.sin(2.007*phase)+.55*math.sin(3.012*phase)
            core+=(.13+.34*power)*bloom*math.sin(math.pi*u)
        else:
            core+=.28*math.sin(2*phase)
        env=min(1,t/.003)*(1-u)**(1.85-.55*power)
        wave.append((.26 if lift else .19)*(1+.35*power)*env*math.tanh(1.45*core))
    return wave

def warm_notes():
    for stage in range(6):
        for lift in (True,False):
            bounce(lift,stage)
    from score import CHORDS
    for n in set(PHRASE):
        response(n-12)
    for notes in CHORDS:
        for n in notes[1:4]:
            response(n)
            pad_tone(n)
    player=Instrument()
    for step in range(2*len(CHORDS)):
        for delta in (-1,0,35):
            player.step=step
            player.streak=3
            player.sparkle(True)
            player.landing(delta)
            player.sparkle(False,delta)
            for f,_,length,_,timbre in player.notes:
                plucked(f,length,timbre)
            player.notes.clear()
    for side in (-1,1):
        for index in range(len(PHRASE)):
            player.gesture((side,True,index))
            player.gesture((1,False,index))
            for f,_,length,_,timbre in player.notes:
                plucked(f,length,timbre)
            player.notes.clear()

class Instrument:
    def __init__(self):
        self.notes=deque(maxlen=40)
        self.impacts=deque(maxlen=6)
        self.space=Space()
        self.step=0
        self.melody=PHRASE
        self.cursor=0
        self.streak=0
    def pluck(self,midi,level,length,delay=0,bright=.2):
        self.space.remaining=max(self.space.remaining,int(3.6*RATE))
        step=SIZE*440*2**((midi-69)/12)/RATE
        self.notes.append([step,level,round(length*RATE),-round(delay*RATE),bright])
    def gesture(self,event):
        side,match,index=event
        if match:
            n=self.melody[self.cursor]
            self.cursor=(self.cursor+1)%len(self.melody)
            self.space.band.strafe(n,side)
            self.space.follow(n-12,.052)
            self.pluck(n-12,.074,.49,bright=.08)
            return n-12
        else:
            self.pluck(50,.17,.1,bright=.04)
    def sparkle(self,lift,delta=0):
        chord=voicing(self.step if lift else max(0,self.step-1))
        tones=chord[1:4] if lift else chord[1:4][::-1]
        self.impacts.append((bounce(lift,min(5,self.streak)),0))
        gain=.039 if lift else .032+.012*max(-1,min(1,delta/60))
        for j,n in enumerate(tones):
            delay=(0,.046,.098)[j]
            self.pluck(n,gain*(1-.17*j),.36,delay,.08)
            self.space.follow(n,gain*.24,delay)
        self.space.pad.enter(tones,self.space.band.beat)
        self.space.remaining=int(4.6*RATE)


    def landing(self,delta,interval=.54):
        chord=voicing(self.step)
        self.step+=1
        power=min(1,abs(delta)/60)
        self.streak=self.streak+1 if delta>0 else 0
        self.space.band.landing(self.step-1,delta,self.streak,interval)
        self.pluck(chord[0],.19+.09*power,.78,bright=.16)
        if delta>0:
            count=4 if self.streak>=3 or delta>=30 else 3
            for i,n in enumerate(chord[1:1+count]):
                self.pluck(n,.075+.045*power,.94,.018*i,.18)
            if self.streak>=3:
                self.pluck(chord[0]+12,.12,.68,.105,.10)
        elif delta<0:
            self.pluck(chord[0]+7,.18,.54,.018,.4)
            self.pluck(chord[0]-.15,.12*power,.7,.035,.55)
        else:
            self.pluck(chord[0]+12,.11,.42)
    def block(self,n):
        mix=[0.]*n
        for _ in range(len(self.impacts)):
            clip,pos=self.impacts.popleft()
            for i in range(min(n,len(clip)-pos)):
                mix[i]+=clip[pos+i]
            if pos+n<len(clip):
                self.impacts.append((clip,pos+n))
        for _ in range(len(self.notes)):
            f,level,length,pos,timbre=self.notes.popleft()
            clip=plucked(f,length,timbre)
            for i in range(max(0,-pos),min(n,length-pos)):
                mix[i]+=level*clip[pos+i]
            if pos+n<length:
                self.notes.append([f,level,length,pos+n,timbre])
        return mix

def halo(canvas,s,event,age,intensity):
    if not 0<=age<.36 or not intensity:
        return
    side,match,index=event
    u=age/.36
    radius=17+25*(1-(1-u)**3)*intensity
    x,y=320+83*side,85
    hue=('#5dfbd1','#70dfff','#fff2af','#a89bff')[index%4] if match else '#ff615c'
    for i in range(10):
        theta=i*math.tau/10+side*u*.7
        dx,dy=math.cos(theta),math.sin(theta)
        far=radius+8*(1-u)*intensity
        canvas.create_line((x+dx*radius)*s,(y+dy*radius*.7)*s,
                           (x+dx*far)*s,(y+dy*far*.7)*s,
                           fill=hue,width=max(1,3*s*(1-u)*intensity))

# Band-limited saw layers. The brighter harmonics open behind the lead.
def saw(first,last):
    return tuple(sum(SINE[(k*i)&4095]/k for k in range(first,last)) for i in range(SIZE))

WARM=saw(1,4)
AIR=saw(4,15)

@lru_cache(32)
def pad_tone(note):
    """Stereo unison with a slow filter sweep, without a sequencer."""
    step=SIZE*440*2**((note-69)/12)/RATE
    left,right=array('f'),array('f')
    for i in range(3*RATE):
        t=i/RATE
        phase=i*step
        width=phase*.0036+31*math.sin(3*t)
        lo=int(phase-width)&4095
        hi=int(phase+width+197)&4095
        mid=int(phase+63*math.sin(4.5*t))&4095
        sheen=.06+.72*math.sin(math.pi*min(1,t/2.45))**2
        center=.28*SINE[mid]
        left.append(center+.52*WARM[lo]+.18*WARM[hi]+sheen*AIR[lo])
        right.append(center+.52*WARM[hi]+.18*WARM[lo]+sheen*AIR[hi])
    return left,right

class TrancePad:
    """Stretch only the three notes just played. New jumps release older swells."""
    def __init__(self):
        self.parts=[]
        self.beat=.54
        self.pulse=0.

    def enter(self,tones,beat):
        self.beat=beat
        for part in self.parts:
            if part[2] is None:
                part[2]=0
        for n,delay in zip(tones,(.115,.163,.215)):
            self.parts.append([n,-round(delay*RATE),None])

    def mix(self,left,right):
        if not self.parts:
            return
        # Update envelopes in short ramps to keep the speech and input threads free.
        for base in range(0,len(left),64):
            count=min(64,len(left)-base)
            def pump(offset):
                phase=self.pulse+offset/(RATE*self.beat)
                return .86-.14*math.cos(math.tau*phase)
            for part in self.parts:
                note,pos,release=part
                if pos+count<=0 or pos>=3*RATE:
                    continue
                a,b=pad_tone(note)
                def level(offset):
                    t=max(0,(pos+offset)/RATE)
                    attack=min(1,t/.32)
                    tail=max(0,min(1,(3-t)/1.85))
                    cross=1 if release is None else max(0,1-(release+offset)/(.95*RATE))
                    return .038*attack*tail*cross*cross*(3-2*cross)*pump(offset)
                gain=level(0)
                slope=(level(count)-gain)/count
                for j in range(max(0,-pos),min(count,len(a)-pos)):
                    g=gain+slope*j
                    left[base+j]+=a[pos+j]*g
                    right[base+j]+=b[pos+j]*g
            self.pulse=(self.pulse+count/(RATE*self.beat))%1
            for part in self.parts:
                part[1]+=count
                if part[2] is not None:
                    part[2]+=count
        self.parts=[p for p in self.parts if p[1]<3*RATE and
                    (p[2] is None or p[2]<.95*RATE)]

# Unison echoes. Identical timing for every pitch preserves the player's rhythm.
# delay, attack, duration, stereo pan, relative level, harmonic weights
PARTS=((.105,.065,.56,-.48,1.,(.72,.19,.09)),
       (.335,.012,.39,.52,.64,(.86,.11,.03)),
       (.545,.135,1.03,.08,.59,(.59,.27,.14)))

@lru_cache(48)
def response(note):
    f=SIZE*440*2**((note-69)/12)/RATE
    size=round(max(delay+duration for delay,_,duration,*_ in PARTS)*RATE)
    left=array('f',[0.])*size
    right=array('f',[0.])*size
    for delay,attack,duration,pan,gain,(a,b,c) in PARTS:
        start=round(delay*RATE)
        for i in range(round(duration*RATE)):
            t=i/RATE
            p=int(i*f)
            env=min(1,t/attack)*((duration-t)/duration)**1.6
            v=gain*env*(a*SINE[p&4095]+b*SINE[(2*p)&4095]+c*SINE[(3*p)&4095])
            left[start+i]+=v*(1-pan)
            right[start+i]+=v*(1+pan)
    return left,right

class Space:
    def __init__(self):
        self.band=Ensemble()
        self.pad=TrancePad()
        self.voices=deque(maxlen=36)
        self.lines=[deque([0.]*n) for n in (743,953,1171,1481)]
        self.remaining=0
        self.diffusers=[deque([0.]*n) for n in (211,307,379,463)]
        self.echo_l=deque([0.]*4860)
        self.echo_r=deque([0.]*7290)
        self.filters=(0.,)*6

    def follow(self,note,gain,delay=0):
        self.voices.append((-round(delay*RATE),note,gain))

    def render(self,dry):
        n=len(dry)
        left=dry.copy()
        right=dry.copy()
        for _ in range(len(self.voices)):
            pos,note,gain=self.voices.popleft()
            l,r=response(note)
            for i in range(max(0,-pos),min(n,len(l)-pos)):
                left[i]+=gain*l[pos+i]
                right[i]+=gain*r[pos+i]
            if pos+n<len(l):
                self.voices.append((pos+n,note,gain))
        self.pad.mix(left,right)
        self.band.mix(left,right)
        # Early reflections scatter the attack. A damped feedback network
        # sustains the hall while the separate cross-delay alternates ears.
        a,b,c,d=self.lines
        e,f,g,h=self.diffusers
        el,er=self.echo_l,self.echo_r
        x,y,z,w,dl,dr=self.filters
        for i in range(n):
            l,r=left[i],right[i]
            dl+=.43*(el.popleft()-dl)
            dr+=.43*(er.popleft()-dr)
            el.append(r+.39*dr)
            er.append(l+.39*dl)
            l1=e.popleft()-.62*l
            r1=f.popleft()-.62*r
            e.append(l+.62*l1)
            f.append(r+.62*r1)
            l2=g.popleft()-.57*l1
            r2=h.popleft()-.57*r1
            g.append(l1+.57*l2)
            h.append(r1+.57*r2)
            x+=.68*(a.popleft()-x)
            y+=.68*(b.popleft()-y)
            z+=.68*(c.popleft()-z)
            w+=.68*(d.popleft()-w)
            a.append(l2+.434*(x+y+z+w))
            b.append(r2+.434*(x-y+z-w))
            c.append(l2+.434*(x+y-z-w))
            d.append(r2+.434*(x-y-z+w))
            fade=min(1,max(0,self.remaining-i)/14400)
            left[i]=fade*(.86*l+.24*dl+.225*(x+z))
            right[i]=fade*(.86*r+.22*dr+.225*(y-w))
        self.filters=x,y,z,w,dl,dr
        self.remaining=max(0,self.remaining-n)
        return zip(left,right)
