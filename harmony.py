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

def warm_notes():
    from score import CHORDS
    player=Instrument()
    for notes in CHORDS:
        bowed(notes[1:4])
        bowed((notes[0]+12,notes[0]+19))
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
        self.space=Space()
        self.step=0
        self.melody=PHRASE
        self.cursor=0
        self.streak=0
    def pluck(self,midi,level,length,delay=0,bright=.2):
        self.space.remaining=int(3.6*RATE)
        step=SIZE*440*2**((midi-69)/12)/RATE
        self.notes.append([step,level,round(length*RATE),-round(delay*RATE),bright])
    def gesture(self,event):
        side,match,index=event
        if match:
            n=self.melody[self.cursor]
            self.cursor=(self.cursor+1)%len(self.melody)
            self.space.band.strafe(n,side)
            self.pluck(n,.074,.49,bright=.28 if side==1 else .16)
            self.pluck(n+12,.033,.36,.078)
        else:
            self.pluck(50,.17,.1,bright=.04)
    def sparkle(self,lift,delta=0):
        chord=voicing(self.step if lift else max(0,self.step-1))
        tones=chord[1:4] if lift else chord[1:4][::-1]
        gain=.095 if lift else .085+.04*max(-1,min(1,delta/60))
        for j,n in enumerate(tones):
            delay=(0,.032,.079)[j]
            self.pluck(n+24,gain*(1-.17*j),.28,delay,.32)
            self.pluck(n+36.08,gain*.21,.145,delay+.009,.07)
        if not lift:
            self.pluck(chord[0]+12,.31,.19,bright=.33)

    def landing(self,delta,interval=.54):
        chord=voicing(self.step)
        self.space.swell(chord,delta)
        self.step+=1
        power=min(1,abs(delta)/60)
        self.streak=self.streak+1 if delta>0 else 0
        self.space.band.landing(self.step-1,delta,self.streak,interval)
        self.pluck(chord[0],.19+.09*power,.78,bright=.16)
        if delta>0:
            count=4 if self.streak>=3 or delta>=30 else 3
            for i,n in enumerate(chord[1:1+count]):
                self.pluck(n,.12+.07*power,.94,.018*i,.18)
            if self.streak>=3:
                self.pluck(chord[-1]+12,.11,.68,.105,.31)
        elif delta<0:
            self.pluck(chord[0]+7,.18,.54,.018,.4)
            self.pluck(chord[0]-.15,.12*power,.7,.035,.55)
        else:
            self.pluck(chord[0]+12,.11,.42)
    def block(self,n):
        mix=[0.]*n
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

# Bowed timbre with a soft high-frequency rolloff. Detune each stereo pair.
BOW=tuple(.55*SINE[i]+.25*SINE[2*i%SIZE]+.13*SINE[3*i%SIZE]
          +.07*SINE[5*i%SIZE]+.04*SINE[7*i%SIZE] for i in range(SIZE))

@lru_cache(24)
def bowed(notes):
    steps=[SIZE*440*2**((n-69)/12)/RATE for n in notes]
    left,right=array('f'),array('f')
    for i in range(round(1.06*RATE)):
        t=i/RATE
        env=min(1,t/.145,max(0,(1.06-t)/.70))
        l=r=0.
        for j,step in enumerate(steps):
            phase=i*step
            l+=BOW[int(phase*.997+721*j)&4095]
            r+=BOW[int(phase*1.003+721*j+231)&4095]
        left.append(l*env)
        right.append(r*env)
    return left,right

class Space:
    def __init__(self):
        self.band=Ensemble()
        self.voices=deque(maxlen=3)
        self.lines=[deque([0.]*n) for n in (743,953,1171,1481)]
        self.remaining=0
        self.diffusers=[deque([0.]*n) for n in (211,307,379,463)]
        self.echo_l=deque([0.]*4860)
        self.echo_r=deque([0.]*7290)
        self.filters=(0.,)*6

    def swell(self,chord,delta):
        notes=chord[1:4] if delta>=0 else (chord[0]+12,chord[0]+19)
        self.voices.append((0,bowed(notes),.105+.045*min(1,abs(delta)/60)))

    def render(self,dry):
        n=len(dry)
        left=dry.copy()
        right=dry.copy()
        for _ in range(len(self.voices)):
            pos,clip,gain=self.voices.popleft()
            l,r=clip
            for i in range(min(n,len(l)-pos)):
                left[i]+=gain*l[pos+i]
                right[i]+=gain*r[pos+i]
            if pos+n<len(l):
                self.voices.append((pos+n,clip,gain))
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
