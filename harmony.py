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
        self.notes=deque(maxlen=20)
        self.step=0
        self.streak=0
    def pluck(self,midi,level,length,delay=0,bright=.2):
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
    def landing(self,delta):
        chord=CHORDS[self.step%4]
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
