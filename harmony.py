"""Movement-driven instrumental voices. Only takeoffs advance the melody."""
from collections import deque
from functools import lru_cache
from array import array
import math
import random

from score import chord as voicing, Ensemble, brighten, rock_sample
# Two takeoffs per chord. Repeat the opening contour with a different ending.
PHRASE=(69,72,74,69, 69,72,67,64, 67,70,69,65, 69,72,67,64)
THEMES=(
    PHRASE,
    (72,69,65,69, 72,69,67,69, 70,67,65,69, 72,69,67,64),
    (65,69,69,74, 72,69,67,64, 62,67,65,69, 72,69,67,64),
    (69,65,69,74, 72,65,67,69, 70,67,69,65, 64,69,67,64),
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
            player.step=player.cursor
            player.streak=0
            player.major=False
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

@lru_cache(24)
def lead(note):
    """A soft reed-like synth with a stable center and two wide chorus voices."""
    hz=440*2**((note-69)/12)
    left,right=array('f'),array('f')
    for i in range(round(.72*RATE)):
        t=i/RATE
        p=math.tau*hz*t+.12*math.sin(30*t)*min(1,t/.24)
        env=min(1,t/.024)*min(1,(.72-t)/.42)**2
        color=.32+.45*math.exp(-6*t)
        center=.88*math.sin(p)
        for channel,side in ((left,-1),(right,1)):
            q=p+side*(.46+.0023*p+.24*math.sin(7*t))
            v=math.sin(q)+color*(.55*math.sin(2*q)+.33*math.sin(3*q)+.16*math.sin(4*q))
            channel.append(.215*env*(center+.72*v))
    return left,right

@lru_cache(6)
def launch(stage):
    """Dry stereo air burst around a short, fixed-frequency pressure pulse."""
    power=stage/5
    out=(array('f'),array('f'))
    for side,channel in enumerate(out):
        rng=random.Random(171+side)
        low=high=0.
        for i in range(round(.17*RATE)):
            t=i/RATE
            p=math.tau*83*t
            pulse=math.tanh(1.7*math.sin(p)+.52*math.sin(2*p))
            body=.235*pulse*math.exp(-t/.041)
            high+=.57*(rng.uniform(-1,1)-high)
            low+=.14*(high-low)
            air=(high-low)*(.26*math.exp(-t/.012)+
                            (.105+.14*power)*math.exp(-((t-.045-side*.009)/.035)**2))
            env=min(1,t/.0018,(.17-t)/.025)
            channel.append(env*((1+.36*power)*body+air))
    return out

@lru_cache(6)
def landing_hit(stage):
    wave=array('f')
    phase=0.
    for i in range(round(.16*RATE)):
        t=i/RATE
        phase+=math.tau*(68+186*math.exp(-t/.022))/RATE
        bend=(1.6+.15*stage)*math.exp(-t/.052)*math.sin(2*phase)
        core=math.sin(phase+bend)+.28*math.sin(2*phase)
        env=min(1,t/.003)*(1-t/.16)**(1.85-.11*stage)
        wave.append(.14*(1+.07*stage)*env*math.tanh(1.45*core))
    return wave

def warm_notes():
    for stage in range(6):
        launch(stage)
        landing_hit(stage)
    from score import CHORDS,MAJOR
    for n in set().union(*THEMES):
        lead(n)
        lead(brighten(n))
        for voice in ('guitar','double'):
            rock_sample(voice,brighten(n)-12)
    for notes in CHORDS+MAJOR:
        for n in notes[1:4]:
            pad_tone(n)

class Instrument:
    def __init__(self):
        self.impacts=deque(maxlen=6)
        self.space=Space()
        self.step=0
        self.melody=PHRASE
        self.cursor=0
        self.streak=0
        self.major=False

    def strafe(self,side):
        # Two inner voices of the same chord. Never move the lead cursor.
        notes=voicing(self.step,self.major)
        self.space.band.strafe(notes[1 if side<0 else 2],side)
        self.space.remaining=max(self.space.remaining,2*RATE)

    def gesture(self,event):
        side,match,_=event
        self.space.pan=.16*side if match else 0.

    def sparkle(self,lift,delta=0):
        stage=min(5,self.streak)
        if lift:
            self.space.launches.append((launch(stage),0))
            self.step=self.cursor
            self.major=self.streak>=3
            chord=voicing(self.step,self.major)
            note=self.melody[self.cursor]
            if self.major:
                note=brighten(note)
            self.space.band.takeoff(note,chord[0],self.streak)
            self.cursor=(self.cursor+1)%len(self.melody)
            self.space.voices.append((0,note))
            self.space.pad.enter(chord[1:4],self.space.band.beat)
            self.space.remaining=int(4.6*RATE)
        else:
            self.impacts.append((landing_hit(stage),0))
            self.space.remaining=max(self.space.remaining,2*RATE)

    def landing(self,delta,interval=.54):
        self.streak=self.streak+1 if delta>0 else 0
        self.space.band.landing(self.step,delta,self.streak,interval,self.major)

    def block(self,n):
        mix=[0.]*n
        for _ in range(len(self.impacts)):
            clip,pos=self.impacts.popleft()
            for i in range(min(n,len(clip)-pos)):
                mix[i]+=clip[pos+i]
            if pos+n<len(clip):
                self.impacts.append((clip,pos+n))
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

        self.launches=deque(maxlen=4)
        self.pan=0.
        self.balance=0.

    def render(self,dry):
        n=len(dry)
        left=dry.copy()
        right=dry.copy()
        start=self.balance
        self.balance+=.35*(self.pan-start)
        self.pan*=.82
        for _ in range(len(self.voices)):
            pos,note=self.voices.popleft()
            l,r=lead(note)
            for i in range(min(n,len(l)-pos)):
                pan=start+(self.balance-start)*i/n
                left[i]+=(1-pan)*l[pos+i]
                right[i]+=(1+pan)*r[pos+i]
            if pos+n<len(l):
                self.voices.append((pos+n,note))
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
            left[i]=fade*(.86*l+.135*dl+.225*(x+z))
            right[i]=fade*(.86*r+.13*dr+.225*(y-w))
        self.filters=x,y,z,w,dl,dr
        self.remaining=max(0,self.remaining-n)
        self.band.mix_drums(left,right)
        # Mix after all sends so the takeoff transient never repeats.
        for _ in range(len(self.launches)):
            clip,pos=self.launches.popleft()
            for i in range(min(n,len(clip[0])-pos)):
                left[i]+=clip[0][pos+i]
                right[i]+=clip[1][pos+i]
            if pos+n<len(clip[0]):
                self.launches.append((clip,pos+n))
        return zip(left,right)
