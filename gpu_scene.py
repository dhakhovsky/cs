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
        self.angle=None
        self.last=None
        self.rain_key=None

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

    def disc(self,x,y,w,h,color,opacity,dx=0,dy=0):
        self.sprite(x,y,w,h,color,opacity,6,z=dx,v=dy)

    def wisp(self,x,y,tx,ty,radius,color):
        dx,dy=tx-x,ty-y
        length=math.hypot(dx,dy)
        self.sprite((x+tx)/2,(y+ty)/2,length+4*radius,4*radius,
                    color,1,7,math.atan2(dy,dx),length,radius)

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

    def rain_glyph(self,x,y,glyph,color,size,opacity):
        # One atlas sprite includes both the glyph and its halo.
        edge=CELL*size/EM
        self.items.append([x,y,edge,edge,*rgb(color),self.alpha*self.depth*opacity,
                           8,0,GLYPHS.find(glyph),0])

    def create_text(self,x,y,text,fill,font,**kw):
        if fill=='#030609':
            return  # One shader pass composites the glyph and its soft shadow.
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
            # Reuse the background independently of the high-rate steering pass.
            key=(w,h,s,data['rain'],data['intensity'],self.alpha,int(now*30))
            if key!=self.rain_key:
                for self.depth,weight in ((.81,.43),(1.,1.)):
                    hop_fx.rain(self,w,h,s*self.depth,data['rain'],now*self.depth,
                                data['intensity']*weight,layer=int(self.depth<1),
                                levels=data.get('rain_levels',()))
                self.rain_key=key
                self.rain_items=self.items.copy()
            else:
                self.items.extend(self.rain_items)
        self.x,self.y=x-l,y-t
        cx,cy=(400 if corner=='center' else 320)*s,steering.DIAL_Y*s
        steer=data['steer'].copy()
        angle=steer['angle']
        dt=now-self.last if self.last is not None else 1
        self.last=now
        if angle is None or dt>.12:
            self.angle=angle
        if angle is not None:
            if self.angle is None or abs((angle-self.angle+180)%360-180)>85:
                self.angle=angle
            self.angle+=((angle-self.angle+180)%360-180)*(1-math.exp(-dt*150))
            steer['angle']=self.angle
        age=data.get('jump_age')
        if age is not None and age+elapsed<.32:
            u=(age+elapsed)/.32
            self.sprite(cx,cy,66*s,66*steering.TILT*s,'#ffffff',1-u*u,3,z=.12+.76*math.sqrt(u))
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
                reach=math.hypot(w,h)*(.59+.30*hop_fx.strength(net))*intensity
                sprite=[*hop_fx.burst_origin(w,h,int(at*1000)),reach,max(.6,h/1080),1,1,1,.065,4,0,0,0]
                for i in (0,768):
                    yield array('f',[w,h,u,int(at*1000)%4096+i])+array('f',sprite)*768,768
        for i in range(0,len(self.items),1024):
            part=self.items[i:i+1024]
            buf=array('f',[w,h,0,0])
            for row in part:
                buf.extend(row)
            yield buf,len(part)
