"""Translate the same HUD layout into ordered GPU sprite batches."""
import math
from functools import lru_cache
from array import array
import hop_fx
import steering

GLYPHS=''.join(map(chr,range(32,127)))+'↑↓→←°·—−…↔✓×'
CELL=128
EM=96

@lru_cache(128)
def rgb(color):
    return tuple((v/255)**.95 for v in bytes.fromhex(color[1:]))

class Scene:
    def __init__(self,widths):
        self.widths=widths
        self.items=[]
        self.alpha=1
        self.x=self.y=0
        self.trail=[]
        self.angle=None
        self.last=None

    def sprite(self,x,y,w,h,color,alpha,kind,angle=0,z=0,v=0):
        self.items.append([x+self.x,y+self.y,w,h,*rgb(color),alpha*self.alpha,kind,angle,z,v])

    def delete(self,tag):
        pass

    def move(self,tag,x,y):
        for item in self.items[self.local:]:
            item[0]+=x
            item[1]+=y

    def create_line(self,*points,fill,width,**kw):
        for j in range(0,len(points)-2,2):
            x,y,a,b=points[j:j+4]
            length=math.hypot(a-x,b-y)
            self.sprite((a+x)/2,(b+y)/2,length+width+8,width+8,fill,1,0,
                        math.atan2(b-y,a-x),width/2,length/2)

    def create_polygon(self,x,y,u,v,a,b,fill,**kw):
        # Rotate into the triangle's base frame. Pack apex offset and height sign.
        dx,dy=u-x,v-y
        width=math.hypot(dx,dy)
        if width<.01:
            return
        along=((a-x)*dx+(b-y)*dy)/width
        height=((b-y)*dx-(a-x)*dy)/width
        if abs(height)<.01:
            return
        # Symmetric bounds include obtuse facets whose apex overhangs the base.
        offset=along-width/2
        extent=max(width/2,abs(offset))
        self.sprite((x+u)/2-dy*height/(2*width),(y+v)/2+dx*height/(2*width),
                    2*extent,abs(height),fill,1,5,math.atan2(dy,dx),offset,
                    math.copysign(width/2,height))

    def create_rectangle(self,x,y,a,b,fill,**kw):
        self.create_line((x+a)/2,y,(x+a)/2,b,fill=fill,width=abs(a-x))

    def text(self,x,y,text,fill,size,limit=None,opacity=1):
        chars=[max(0,GLYPHS.find(c)) for c in str(text)]
        widths=[EM*.115 if ch=="\u2009" else self.widths[c] for ch,c in zip(str(text),chars)]
        total=sum(widths)
        scale=min(size/EM,(limit or 10000)/max(1,total))
        x=round(x-total*scale/2)
        y=round(y)
        for c,advance in zip(chars,widths):
            dx=advance*scale
            if c:
                self.sprite(x+dx/2,y,CELL*scale,CELL*scale,fill,opacity,2,z=c)
            x+=dx

    def create_text(self,x,y,text,fill,font,**kw):
        if fill=='#030609':
            return  # One shader pass composites the glyph and its soft shadow.
        if kw.get('tags')=='rain':
            depth=self.depth
            self.sprite(x,y,22*depth,28*depth,fill,.12*depth,1)
            self.text(x,y,text,fill,abs(font[1]),opacity=.58*depth)
        else:
            self.text(x,y,text,fill,abs(font[1]))

    def frame(self,rect,corner,data,now,elapsed,layout,draw):
        l,t,r,b=rect
        w,h=r-l,b-t
        self.items=[]
        self.alpha=data['alpha']
        recap=data['summary']
        s,x,y,_,_=layout(rect,corner,data['zoom'],recap)
        self.x=self.y=0
        if s<.4:
            return
        if data.get('rain'):
            for self.depth,weight in ((.81,.43),(1.,1.)):
                hop_fx.rain(self,w,h,s*self.depth,data['rain'],now*self.depth,data['intensity']*weight)
        self.x,self.y=x-l,y-t
        cx,cy=(400 if corner=='center' else 320)*s,steering.DIAL_Y*s
        steer=data['steer'].copy()
        angle=steer['angle']
        dt=now-self.last if self.last is not None else 1
        self.last=now
        if angle is None or dt>.12:
            self.trail.clear()
            self.angle=angle
        if angle is not None:
            if self.angle is None or abs((angle-self.angle+180)%360-180)>85:
                self.angle=angle
                self.trail.clear()
            self.angle+=((angle-self.angle+180)%360-180)*(1-math.exp(-dt*85))
            steer['angle']=self.angle
            self.trail.append((now,math.radians(self.angle),steer.get('needle',22)))
        self.trail=[pair for pair in self.trail if now-pair[0]<.095][-12:]
        for at,a,length in self.trail:
            tx,ty=steering.project(math.degrees(a),length,steering.LIFT)
            self.sprite(cx+(tx-320)*s,cy+(ty-steering.DIAL_Y)*s,18*s,18*s,
                        '#cbf7ff',.19*(1-(now-at)/.095)*data['intensity'],1)
        age=data.get('jump_age')
        if age is not None and age+elapsed<.32:
            u=(age+elapsed)/.32
            self.sprite(cx,cy,66*s,40*s,'#ffffff',1-u*u,3,z=.12+.76*math.sqrt(u))
        self.local=len(self.items)
        draw(self,dict(data,jump_age=None,steer=steer),s,corner=='center')
        self.x=self.y=0
        if recap:
            for key,off,size,color in [('stats',46,17,'#60ebbe'),('cue',20,16,'#eff6ff')]:
                self.text(w/2,h-12-off*s,recap[key],color,size*s,620*s)

    def batches(self,w,h,fire,now,intensity):
        if fire and intensity:
            at,net=fire[-1]
            u=(now-at)/hop_fx.FIRE_TIME
            if 0<=u<1:
                reach=math.hypot(w,h)*(.46+.24*hop_fx.strength(net))*intensity
                sprite=[w/2,h/2,reach,max(.6,h/1080),1,1,1,.10,4,0,0,0]
                for i in (0,768):
                    yield array('f',[w,h,u,int(at*1000)%4096+i]+sprite*768),768
        for i in range(0,len(self.items),1024):
            part=self.items[i:i+1024]
            buf=array('f',[w,h,0,0])
            for row in part:
                buf.extend(row)
            yield buf,len(part)
