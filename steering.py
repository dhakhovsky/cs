"""Live, focus-scoped mouse path and strafe key comparison."""
from collections import deque
import math

class Steering:
    def __init__(self):
        self.path=deque()
        self.trail=deque()
        self.edges={}
        self.switch=None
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
        return dict(angle=angle,key=k,mouse=m,state=state,mouse_after_key_ms=delay,history=history)

DIAL_Y=65

def needle_length(speed):
    # The ticks end at 39. Reserve clearance for the speed and angle labels.
    return 12+min(48,max(0,speed)*.14) if speed is not None else 22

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
    def point(deg,r):
        rad=math.radians(deg)
        return (cx+math.cos(rad)*r,cy-math.sin(rad)*r)
    for side,key in [(-1,'A'),(1,'D')]:
        active=key in keys
        x=cx+side*105
        line([cx+side*40,cy,x,cy],ink,5)
        line([cx+side*40,cy,x,cy],tint if active else gray,2)
        line([x-9,cy,x+9,cy],ink,30)
        label(x,cy,key,tint if active else gray,21 if active else 15)
    for deg in range(0,360,15):
        major=deg%45==0
        pts=(*point(deg,33 if major else 36),*point(deg,39))
        line(pts,ink,4)
        line(pts,white if major else gray,2 if major else 1)
    if a is not None:
        length=steer.get("needle",22)
        tip=point(a,length)
        shaft=[cx,cy,*tip]
        back=length-min(10,length*.48)
        wing=math.degrees(math.atan2(4.5,back))
        radius=math.hypot(back,4.5)
        head=[*point(a-wing,radius),*tip,*point(a+wing,radius)]
        for path in (shaft,head):
            line(path,ink,8)
            line(path,tint,4)
    line([cx-1,cy,cx+1,cy],white,5)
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
    for x,key in [(250,'W'),(390,'S')]:
        label(x,cy-39,key,mint if key in keys else gray,14)
