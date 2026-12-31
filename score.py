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
    length={'wood':.38,'air':.91,'felt':.65,'bass':.49,'kick':.26}[voice]
    for i in range(int(RATE*length)):
        t=i/RATE
        p=t*f
        if voice=='felt':
            v=sin(p+.26*exp(-12*t)*sin(2.003*p))+.25*sin(p*1.005)+.09*sin(3.01*p)
            v*=exp(-6*t)
        elif voice=='wood':
            v=(sin(p+.38*exp(-100*t))+.48*sin(4.03*p)*exp(-34*t)
               +.19*sin(6.72*p)*exp(-65*t))*exp(-9*t)
        elif voice=='air':
            breath=.055*sin(31*t)+.033*sin(19*t)
            v=(sin(p+breath)+.6*sin(.994*p-breath)+.36*sin(2.01*p+breath)
               +.16*sin(3*p+.1*sin(9*t)))*sin(3.14159*t/length)**2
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
        sample('air',notes[2])
        sample('air',notes[4])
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
        if delta<=0:
            return
        self.strike('air',notes[2],.032,-.66,.024)
        self.strike('air',notes[4],.027,.66,.071)
        # The downbeat follows real landings. Offbeats answer in alternating ears.
        pattern=((1,3,4),(2,4,3),(3,2,4),(4,3,2))[step%4]
        for j,index in enumerate(pattern[:min(streak,3)]):
            self.strike('felt',notes[index],.050-.011*j,
                        (-1)**(j+step)*.43,self.beat*(.23,.52,.76)[j])
        if streak>=2:
            self.strike('wood',notes[1],.055,.4*(-1)**step,self.beat*.5)
        if streak>=4:
            self.strike('wood',notes[1],.028,-.35,self.beat*.78)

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

# Interlocking upper and lower bowed phrases. Degrees refer to the current
# chord, so changing direction or retriggering a jump never restarts a phrase.
MELODY=((2,1.5),(3,.5),(4,1),(2,1),(1,.75),(2,.75),(3,1.5),(1,1),
        (3,1),(2,.5),(1,.5),(2,2),(4,1),(3,.5),(2,1.5),(1,1))
WAVE=tuple(sum(a*sin(tau*k*i/4096) for k,a in enumerate(
    (0,.72,.29,.18,.10,.056,.036,.018,.012))) for i in range(4096))

def table(weights):
    return tuple(sum(a*sin(tau*k*i/4096) for k,a in enumerate(weights,1)) for i in range(4096))

# Different spectral envelopes for the upper line, inner voice and bass.
TIMBRES=(WAVE,table((.76,.14,.25,.045,.09)),table((.68,.41,.22,.08,.03)),
         table((.81,.24,.08,.02)))

class Atmosphere:
    """Overlapping viola and cello notes with independent bows and vibrato."""
    def __init__(self):
        self.remaining=self.until=self.cursor=0
        self.level=0.
        self.voices=[]
        self.notes=CHORDS[0]
        self.streak=0
        self.motif=deque(maxlen=4)
        self.onset=0
        self.last_inner=50

    def touch(self,step,streak,lead=None):
        if not self.remaining:
            self.cursor=step%len(MELODY)
            self.until=0
            self.voices.clear()
            self.motif.clear()
        self.notes=chord(max(0,step-1))
        self.streak=streak
        if lead is not None:
            self.motif.append(lead)
            self.onset=int(.115*RATE)
        self.remaining=5*RATE

    def bow(self,note,length,level,pan,part=0,delay=0):
        increment=4096*440*2**((note-69)/12)/RATE
        self.voices.append([increment,-round(delay*RATE),int(length*RATE),level,pan,part])

    def arrange(self):
        degree,beats=MELODY[self.cursor]
        seconds=.60*beats
        # Answer the most recent phrase in diatonic thirds. Retain chord
        # motion when there has been no strafe melody yet.
        if self.motif:
            source=self.motif[-1] if self.remaining>4.4*RATE else self.motif[self.cursor%len(self.motif)]
            upper=source+(3 if source%12 in (2,7,9) else 4)
        else:
            upper=self.notes[degree]+(12 if self.notes[degree]<55 else 0)
        candidates=[n-o for n in self.notes[1:] for o in (0,12) if 41<=n-o<=upper-4]
        inner=min(candidates,key=lambda n:abs(n-self.last_inner)+.65*abs(upper-8-n))
        self.last_inner=inner
        self.bow(upper,seconds+.28,.043+.002*min(3,self.streak),-.42,0,.075)
        self.bow(inner,seconds+.35,.036,.55,1,.014)
        self.bow(self.notes[0],seconds+.36,.043,-.06,2)
        if self.cursor%2:
            self.bow(self.notes[2],.33,.037,.38,3,seconds*.53)
        self.cursor=(self.cursor+1)%len(MELODY)
        self.until+=round(RATE*seconds)

    def mix(self,pcm,volume,duck):
        if not self.remaining or not volume:
            return pcm
        out=array('h',pcm)
        n=len(out)//2
        if self.until<=0:
            self.arrange()
        self.until-=n
        start=self.level
        goal=min(1,self.remaining/(3*RATE))*(.18 if duck else 1.)
        if self.onset>0:
            goal*=.40
            self.onset-=n
        self.level+=(goal-self.level)*(.52 if duck else .36 if goal<self.level else .10)
        left=[0.]*n
        right=[0.]*n
        for voice in self.voices:
            f,pos,length,level,pan,part=voice
            wave=TIMBRES[part]
            for k in range(0,n,32):
                t=(pos+k)/RATE
                vibrato=82*sin((30+pan*4)*t)*min(1,t*4)
                end=t+32/RATE
                slope=(82*sin((30+pan*4)*end)*min(1,end*4)-vibrato)/32
                for i in range(max(k,-pos),min(n,k+32,length-pos)):
                    j=pos+i
                    env=min(1,j/4600,(length-j)/8000)
                    amp=level*env*env*(3-2*env)
                    if part==3:
                        amp=level*min(1,j/200)*(1-j/length)**3
                    phase=j*f+vibrato+(i-k)*slope
                    left[i]+=amp*(1-pan)*wave[int(phase*.998)&4095]
                    right[i]+=amp*(1+pan)*wave[int(phase*1.002+137)&4095]
            voice[1]+=n
        self.voices=[v for v in self.voices if v[1]<v[2]]
        for i in range(n):
            amp=volume*32767*(start+(self.level-start)*i/n)*min(1,(self.remaining-i)/RATE)
            out[2*i]=max(-32767,min(32767,out[2*i]+round(amp*left[i])))
            out[2*i+1]=max(-32767,min(32767,out[2*i+1]+round(amp*right[i])))
        self.remaining=max(0,self.remaining-n)
        return out.tobytes()
