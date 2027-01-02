"""Live, focus-scoped mouse path and strafe key comparison."""
from collections import deque
import math

# Screen coordinates: the far edge of the tilted disc is up.
DIRECTIONS=(('A',-1,0),('D',1,0),('W',0,-1),('S',0,1))

class Steering:
    def __init__(self):
        self.path=deque()
        self.trail=deque()
        self.edges={}
        self.switch=None
        self.fades=[(False,0.,0.)]*len(DIRECTIONS)
        self.key=0
        self.motion=0
        self.x=self.y=0

    def edge(self,kind,side,t):
        if not side:
            return
        old=self.edges.get(kind)
        if old and old[0]==side:
            # Keep a reversal timestamp separate from the last active sample.
            self.edges[kind]=(side,old[1],t,old[3])
            return
        reversed_recently=bool(old and t-old[2]<=.25)
        self.edges[kind]=(side,t,t,reversed_recently)
        other=self.edges.get('mouse' if kind=='key' else 'key')
        if reversed_recently and other and other[3] and other[0]==side and t-other[1]<=.25:
            self.switch=(t,round(1000*(self.edges['mouse'][1]-self.edges['key'][1])))

    def add(self,t,keys,x,y):
        a,d='A' in keys,'D' in keys
        for i,(key,_,_) in enumerate(DIRECTIONS):
            pressed=key in keys
            if pressed!=self.fades[i][0]:
                self.fades[i]=(pressed,t,opacity_at(self.fades[i],t))
        self.key=2 if a and d else int(d)-int(a)
        if self.key in (-1,1):
            self.edge('key',self.key,t)
        while self.path and self.path[0][0]<t-.04:
            self.path.popleft()
        # A decisive reversal should not average away against the old turn.
        if x*self.motion<0 and abs(x)>=2:
            self.path.clear()
        self.path.append((t,x,y))
        self.x=sum(v[1] for v in self.path)
        self.y=sum(v[2] for v in self.path)
        self.motion=(self.x>=2)-(self.x<=-2)
        self.edge('mouse',self.motion,t)
        self.trail.append((t,self.key,self.motion))
        while self.trail and self.trail[0][0]<t-1:
            self.trail.popleft()

    def view(self,t):
        k,m=self.key,self.motion
        angle=round(math.degrees(math.atan2(-self.y,self.x)),1) if m or abs(self.y)>=2 else None
        if k==2:
            state='BOTH KEYS'
        elif not m:
            state='NO TURN' if k or angle is not None else 'IDLE'
        elif not k:
            state='NO KEY'
        else:
            state='MATCH' if k==m else 'OPPOSITE'
        delay=self.switch[1] if self.switch and t-self.switch[0]<1.25 else None
        history=[]
        for stamp,key,motion in self.trail:
            slot=int((t-stamp)*40)
            if 0<=slot<40:
                if history and history[-1][0]==slot:
                    history.pop()
                history.append((slot,key,motion))
        return dict(glows=tuple(opacity_at(f,t) for f in self.fades),angle=angle,key=k,mouse=m,state=state,mouse_after_key_ms=delay,history=history)

DIAL_Y=65
TILT=.39
DEPTH=math.sqrt(1-TILT*TILT)
DISC='#860e20'

def opacity_at(fade,t):
    down,start,initial=fade
    age=max(0,t-start)
    if down:
        # A quick flash settles to a steady glow while held.
        return .65+.35*math.exp(-age/.105)
    u=min(1,age/.25)
    return initial*(1-u*u*(3-2*u))

def paint_disc(canvas,s,steer):
    x,y=320*s,DIAL_Y*s
    r=39*s
    h=r*TILT
    gpu=hasattr(type(canvas),'disc')
    if gpu:
        canvas.disc(x,y,2.6*r,2.6*h,DISC,.54)
    else:
        for size,pattern in ((1.22,'gray12'),(.96,'gray25'),(.68,'gray50')):
            canvas.create_oval(x-r*size,y-h*size,x+r*size,y+h*size,fill=DISC,outline='',
                               stipple=pattern,tags='steering_disc')
    for (_,dx,dy),amount in zip(DIRECTIONS,steer['glows']):
        if amount<=0:
            continue
        if gpu:
            canvas.disc(x,y,2.6*r,2.6*h,'#ff946d',amount,dx,dy)
            continue
        # Approximate the soft shader edge with nested elliptical arcs on Tk.
        angle=math.degrees(math.atan2(-dy,dx))
        for radius,span,width,shade in ((.72,86,8,'#b72a35'),(.83,68,5,'#ff624d'),(.91,44,2,'#ffce96')):
            if amount<.055:
                continue
            pattern=min((.125,.25,.5,.75),key=lambda level:abs(level-amount))
            canvas.create_arc(x-r*radius,y-h*radius,x+r*radius,y+h*radius,
                              start=angle-span/2,extent=span,style='arc',
                              width=max(1,width*s),outline=shade,
                              outlinestipple='gray'+str(int(pattern*100)))

def needle_length(speed,motion=0):
    # In input mode only, use displacement over the last 40 ms, never estimated UPS.
    if speed is None:
        return 26+min(84,max(0,2.8*motion))
    return .39*max(0,speed)

def pointer_tip(angle,length):
    # Fixed tilt keeps vertical motion in the dial plane without nonlinear zoom.
    x,y=project(angle,0,LIFT)
    rad=math.radians(angle)
    return x+length*math.cos(rad),y-TILT*length*math.sin(rad)

LIFT=4

def project(angle,radius,height=0,side=0):
    """Pitch the ground plane toward the viewer. Positive depth recedes."""
    rad=math.radians(angle)
    x=radius*math.cos(rad)-side*math.sin(rad)
    depth=radius*math.sin(rad)+side*math.cos(rad)
    zoom=270/(270+DEPTH*depth-TILT*height)
    return 320+x*zoom,DIAL_Y-(TILT*depth+DEPTH*height)*zoom

def paint(canvas,label,s,steer,keys,gap=0):
    mint,red,gold,white,gray='#66ffcb','#ff615c','#ffd16d','#f5fbff','#91a6b9'
    ink='#071722'
    def line(points,col,w):
        canvas.create_line(*[p*s for p in points],fill=col,width=max(1,w*s),capstyle='round')
    def color(k,m):
        if k==2:return gold
        if not k or not m:return gold if k or m else gray
        return mint if k==m else red
    k,m=steer['key'],steer['mouse']
    tint=color(k,m)
    a=steer['angle']
    cx,cy=320,DIAL_Y
    length=steer.get("needle",26)
    if a is not None and length>0:
        half_width=min(10,6+length*.035,length*.4)
        base=project(a,0,LIFT)
        tip=pointer_tip(a,length)
        if hasattr(type(canvas),'wisp'):
            canvas.wisp(*[v*s for v in (*base,*tip)],half_width*s,tint)
        else:
            # Soft stippled aura around a pale tapered core.
            for size,pattern in ((1.55,'gray12'),(.88,'gray25'),(.44,'gray50')):
                w=half_width*size
                blade=(*project(a,0,LIFT,-w),*project(a,0,LIFT,w),*tip)
                canvas.create_polygon(*(v*s for v in blade),fill=tint,outline='',stipple=pattern)
            line([*base,*tip],white,1.2)
    else:
        if hasattr(type(canvas),'wisp'):
            canvas.sprite(cx*s,cy*s,12*s,10*s,white,.68,1)
        else:
            line([cx-1,cy,cx+1,cy],white,3)
    tilt=round(min(abs(a),180-abs(a))) if a is not None else None
    side='LEFT' if m<0 else 'RIGHT' if m else 'VERTICAL'
    direction='↑' if a and a>0 else '↓'
    text='MOUSE' if a is None else f'{side}  {tilt}°'+(direction if tilt else '')
    if steer["state"] != "IDLE":
        label(320,202+gap,text,tint,16)
        label(320,221+gap,steer['state'],tint,15)
    for y,title in [(240+gap,'KEY'),(252+gap,'MOUSE')]:
        label(203,y,title,white,10)
        line([230,y,410,y],ink,10)
    for slot,key,motion in steer['history']:
        x=408-4.45*slot
        for y,v in [(240+gap,key),(252+gap,motion)]:
            if v:
                y+=0 if v==2 else 2.5*v
                line([x-1,y,x+1,y],color(key,motion),3)
    lag=steer['mouse_after_key_ms']
    if lag is not None:
        msg='TOGETHER' if not lag else ('KEY FIRST' if lag>0 else 'MOUSE FIRST')+f'  {abs(lag)} ms'
        label(320,265+gap,msg,white,11)
