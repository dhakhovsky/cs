"""Movement-driven instrumental voices. Each motion advances an original phrase."""
from collections import deque
import math

# D minor 9, Bb major 7, F add9, C6/9. All melody notes share D minor pentatonic.
CHORDS=((38,53,57,60,64),(34,53,57,62,65),(41,53,57,60,67),(36,52,55,57,62))
PHRASE=(69,72,77,74, 67,69,74,72, 77,81,79,72, 74,69,67,62)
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

class Instrument:
    def __init__(self):
        self.notes=deque(maxlen=40)
        self.space=Space()
        self.step=0
        self.streak=0
    def pluck(self,midi,level,length,delay=0,bright=.2):
        self.space.remaining=int(1.38*RATE)
        step=SIZE*440*2**((midi-69)/12)/RATE
        self.notes.append([step,level,round(length*RATE),-round(delay*RATE),bright])
    def gesture(self,event):
        side,match,index=event
        if match:
            n=PHRASE[index]
            self.pluck(n,.30,.49,bright=.28 if side==1 else .16)
            self.pluck(n+12,.065,.36,.078)
        else:
            self.pluck(50,.17,.1,bright=.04)
    def sparkle(self,lift,delta=0):
        chord=CHORDS[(self.step if lift else self.step-1)%4]
        tones=chord[1:4] if lift else chord[1:4][::-1]
        gain=.14 if lift else .115+.055*max(-1,min(1,delta/60))
        for j,n in enumerate(tones):
            delay=(0,.032,.079)[j]
            self.pluck(n+24,gain*(1-.17*j),.28,delay,.32)
            self.pluck(n+36.08,gain*.21,.145,delay+.009,.07)
        if not lift:
            self.pluck(chord[0]+12,.31,.19,bright=.33)

    def landing(self,delta):
        chord=CHORDS[self.step%4]
        self.space.swell(chord,delta)
        self.step+=1
        power=min(1,abs(delta)/60)
        self.streak=self.streak+1 if delta>0 else 0
        self.pluck(chord[0],.32+.13*power,.78,bright=.16)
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
            for i in range(max(0,-pos),min(n,length-pos)):
                t=pos+i
                phase=int(f*t)
                tail=1-t/length
                env=min(1,t/110)*tail**3
                mix[i]+=level*env*(SINE[phase&4095]+timbre*tail*SINE[(phase*2)&4095]
                                    +.09*SINE[(phase*3)&4095])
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

class Space:
    def __init__(self):
        self.voices=deque(maxlen=3)
        self.lines=[deque([0.]*n) for n in (743,953,1171,1481)]
        self.remaining=0

    def swell(self,chord,delta):
        notes=chord[1:4] if delta>=0 else (chord[0]+12,chord[0]+19)
        steps=[SIZE*440*2**((n-69)/12)/RATE for n in notes]
        self.voices.append((0,steps,.105+.045*min(1,abs(delta)/60)))

    def render(self,dry):
        n=len(dry)
        left=dry.copy()
        right=dry.copy()
        for _ in range(len(self.voices)):
            pos,steps,gain=self.voices.popleft()
            for i in range(n):
                t=(pos+i)/RATE
                env=gain*min(1,t/.145,max(0,(1.06-t)/.70))
                for j,step in enumerate(steps):
                    phase=(pos+i)*step
                    left[i]+=env*BOW[int(phase*.997+721*j)&4095]
                    right[i]+=env*BOW[int(phase*1.003+721*j+231)&4095]
            if pos+n<1.06*RATE:
                self.voices.append((pos+n,steps,gain))
        # Four cross-fed delays with an orthogonal feedback matrix.
        a,b,c,d=self.lines
        for i in range(n):
            x,y,z,w=a.popleft(),b.popleft(),c.popleft(),d.popleft()
            a.append(left[i]+.35*(x+y+z+w))
            b.append(right[i]+.35*(x-y+z-w))
            c.append(left[i]+.35*(x+y-z-w))
            d.append(right[i]+.35*(x-y-z+w))
            fade=min(1,max(0,self.remaining-i)/2400)
            left[i]=fade*(left[i]+.14*(x+z))
            right[i]=fade*(right[i]+.14*(y-w))
        self.remaining=max(0,self.remaining-n)
        return zip(left,right)
