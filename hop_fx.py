"""Short, signed, speed-proportional feedback for completed demo hops."""
from array import array
import io
import math
import os
import random
import threading
import wave

RATE=24000
DURATION=.48
LIMIT=60.0
PEAK=.22

def strength(delta):
    return min(1.,abs(delta)/LIMIT) if math.isfinite(delta) else 0.

def setting(name,default):
    try:
        return min(1.,max(0.,float(os.getenv(name,default))))
    except ValueError:
        return default

def waveform(good):
    """Unit-peak glassy upward sweep or falling rough bass with a hollow tail."""
    rng=random.Random(41)
    samples=[]
    phase=noise=0.
    for i in range(round(RATE*DURATION)):
        t=i/RATE
        u=t/DURATION
        noise=.78*noise+.22*rng.uniform(-1,1)
        hz=490+940*u if good else 76+164*math.exp(-8*u)
        phase+=math.tau*hz/RATE
        if good:
            y=math.sin(phase)+.32*math.sin(2.02*phase)+.17*math.sin(3.07*phase)
            y+=.33*math.sin(math.tau*1730*t)*math.exp(-12*t)
        else:
            y=math.sin(phase+1.1*math.sin(phase*.53))+.52*math.sin(phase*1.08)
            y+=.36*math.sin(phase*2.53)+.65*noise
        samples.append(y*min(1,t/.009)*(1-u)**2)
    peak=max(map(abs,samples))
    return [v/peak for v in samples]

def pcm(source,amount,volume):
    scale=32767*PEAK*amount*volume
    return array('h',(round(v*scale) for v in source))

class Audio:
    def __init__(self):
        self.sounds={sign:waveform(sign) for sign in (True,False)}
        self.busy=threading.Lock()
        self.failed=False

    def play(self,delta,volume):
        if not volume or not strength(delta) or self.failed or not self.busy.acquire(False):
            return
        def worker():
            try:
                import winsound
                with io.BytesIO() as buf:
                    with wave.open(buf,'wb') as wav:
                        wav.setparams((1,2,RATE,0,'NONE',''))
                        wav.writeframes(pcm(self.sounds[delta>0],strength(delta),volume).tobytes())
                    winsound.PlaySound(buf.getvalue(),winsound.SND_MEMORY|winsound.SND_NODEFAULT)
            except (ImportError,RuntimeError,OSError) as error:
                self.failed=True
                print('Overlay audio unavailable:',error,flush=True)
            finally:
                self.busy.release()
        threading.Thread(target=worker,daemon=True).start()

def paint(canvas,s,delta,age,intensity):
    # All decorative strokes stay in the outside 17% of the HUD.
    if not 0<=age<DURATION:
        return
    u=age/DURATION
    amount=strength(delta)*intensity
    if not amount:
        return
    envelope=min(1,u*8+.4,2*(1-u))
    power=amount*envelope
    good=delta>0
    base,accent=('#16e8b4','#c1fff5') if good else ('#ff344e','#ffb192')
    def stroke(points,color,width):
        coords=[c*s for c in points]
        canvas.create_line(*coords,fill='#04101a',width=(width+2*power)*s,joinstyle='round')
        canvas.create_line(*coords,fill=color,width=width*s,joinstyle='round')
    for side in (-1,1):
        edge=320+side*303
        def x(inset):
            return edge-side*inset
        span=130*power
        for sign in (-1,1):
            y=160+sign*span
            stroke([edge,160,edge,y,x(22*power),y+sign*14*power],base,4*power)
        # Speed lines lift and spread on gain. Claws close inward on loss.
        for i in range(5):
            y=160+(i-2)*46*power
            if good:
                start=(12+22*u)*power
                stroke([x(start),y+12*power,x(start+18*power),y-12*power],accent,3*power)
                tip=x((30+44*u)*power)
                cy=y-32*u*power
                stroke([tip-4*power,cy,tip+4*power,cy],base,2*power)
                stroke([tip,cy-5*power,tip,cy+5*power],accent,2*power)
            else:
                reach=(34+32*u+8*(i%2))*power
                stroke([x(7*power),y-15*power,x(reach),y+8*power,
                        x(17*power),y+2*power],base,5*power)
                stroke([x(10*power),y-13*power,x(reach*.75),y+3*power],accent,2*power)
