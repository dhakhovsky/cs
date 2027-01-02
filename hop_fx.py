"""Short, signed, speed-proportional feedback for completed demo hops."""
import math
import os
import random

DURATION=.48
LIMIT=60.0

def strength(delta):
    return min(1.,abs(delta)/LIMIT) if math.isfinite(delta) else 0.

def setting(name,default):
    try:
        return min(1.,max(0.,float(os.getenv(name,default))))
    except ValueError:
        return default

def paint(canvas,s,delta,age,intensity):
    """Twin shock fronts, ballistic fragments and an outlined impact readout."""
    if not 0<=age<DURATION or not intensity or not strength(delta):
        return
    u=age/DURATION
    power=strength(delta)*intensity
    good=delta>0
    colors=(('#073853','#008ea0','#28ffdf','#fff6a1','#ffffff') if good else
            ('#400a24','#aa1439','#ff3948','#ff992e','#ffe9b0'))
    spread=1-(1-u)**4
    decay=1-u*u
    reach=power*spread
    rng=random.Random(739 if good else 938)
    def line(points,ink,width):
        canvas.create_line(*[a*s for a in points],fill=colors[ink],
                           width=max(1,width*s),joinstyle='round')
    # Burst above the central speed reading, clear of the crosshair.
    for side in (-1,1):
        for j in range(3):
            length=(204-29*j)*reach
            ex=320+side*(57+length)
            ey=48-(28-j*6)*reach if good else 48+(32-j*7)*reach
            path=[320+side*57,48+j*4,320+side*(57+length*.62),48+j*4,ex,ey]
            if length>2:
                line(path,0,9*decay*power)
                line(path,2,4*decay*power)
                line(path,3 if j else 4,1)
        # Each side erupts from an impact core. Sparks arc up on gains;
        # a fractured ring and molten shards fall on losses.
        cx=320+side*273
        cy=161
        for ring in range(2):
            radius=(37+ring*22)*reach
            for k in range(4):
                theta=k*math.pi/2+side*u*(1+ring)
                coords=[]
                for j in range(8):
                    a=theta+j*.16
                    r=radius*(1 if good else (1.13 if j%3==0 else .95))
                    coords.extend([cx+.63*r*math.cos(a),cy+r*math.sin(a)])
                if radius>1:
                    line(coords,0,8*decay*power)
                    line(coords,2+ring,3*decay*power)
        for j in range(28):
            direction=rng.choice([-1,1])
            dx=rng.uniform(-41,42)
            dy=direction*rng.uniform(36,121)
            drift=(1 if not good else -1)*u*u*30
            x=cx+dx*reach
            y=cy+(dy+drift)*reach
            tail=(.05+rng.random()*.27)*power*decay
            width=(1+rng.random()*3)*power*decay
            if width<.22:
                continue
            tip=[x,y,x-dx*tail,y-dy*tail]
            line(tip,1,width*2)
            line(tip,3 if j%3 else 2,width)
            if j%4==0:
                canvas.create_polygon(x*s,y*s,(x-dx*tail-width)*s,(y-dy*tail)*s,
                  (x-dx*tail+width)*s,(y-dy*tail)*s,fill=colors[4])
        for j in range(3):
            size=(17-6*j)*power*(1-u)**3
            if size>1:
                line([cx-size,cy,cx+size,cy],j+2,size*.36)
                line([cx,cy-2*size,cx,cy+2*size],j+2,size*.24)
    if power>.18 and u<.82:
        font=('Segoe UI',-round((14+8*power*decay)*s),'bold')
        msg=f'{delta:+.1f} UPS'
        y=(18+7*u)*s
        canvas.create_text(445*s+1,y+1,text=msg,font=font,fill='#050814')
        canvas.create_text(445*s,y,text=msg,font=font,fill=colors[2])

FIRE_TIME=9.0
FIRE_GAP=10.0

def fire_alpha(age):
    return .065*(1-bloom(min(1,max(0,(age/FIRE_TIME-.32)/.68))))

def bloom(t):
    # Ease into motion, then coast through the fading tail.
    return t*t*(3-2*t)

def glint(age,v,angle,lifetime):
    # Per-particle phase and tempo keep neighboring stars out of sync.
    phase=angle+math.tau*age*(1.1+3*(lifetime-.78))
    return max(0.,math.sin(phase))**3 * min(1.,v*10,(1-v)*3)

def burst_origin(width,height,seed):
    """Keep each launch fixed for its lifetime, including across renderers."""
    rng=random.Random(seed)
    inset=rng.uniform(.09,.19)
    edge=inset if rng.random()<.5 else 1-inset
    if rng.random()<.8:
        return width*edge,height*rng.uniform(.22,.74)
    return width*rng.uniform(.25,.75),height*edge

def fireworks(canvas,width,height,delta,age,intensity,seed):
    """One translucent bloom expanding from the screen perimeter."""
    if not 0<=age<FIRE_TIME or not intensity or delta<=0:
        return
    power=strength(delta)*intensity
    rng=random.Random(seed)
    short=min(width,height)
    palette=('#cecece','#ababab','#eeeeee')
    x,y=burst_origin(width,height,seed)
    u=age/FIRE_TIME
    count=24+round(16*power)
    reach=math.hypot(width,height)*(.59*intensity+.30*power)
    rotation=rng.random()*math.tau
    for k in range(count):
        angle=rotation+math.tau*(k+rng.uniform(-.28,.28))/count
        distance=reach*rng.uniform(.38,1.)
        lifetime=rng.uniform(.89,1.)
        if not 0<=u<lifetime:
            continue
        v=u/lifetime
        def point(t):
            r=distance*bloom(t)
            return (x+r*math.cos(angle),y+r*math.sin(angle)+short*.12*t*t)
        head=point(v)
        tail=point(max(0,v-.085))
        w=max(1,min(6,short/800*(2+4*power)*(1-v)))
        canvas.create_line(*tail,*head,fill=palette[k%2],width=w,
                           stipple='gray75' if v<.16 else 'gray50' if v<.37 else 'gray25' if v<.62 else 'gray12',tags='sparks')
        pulse=glint(age,v,angle,lifetime)
        if pulse>.12:
            a,b=head
            radius=min(20.,short/1080*(13+7*power))*pulse
            core=max(.65,radius*.24)
            canvas.create_oval(a-core,b-core,a+core,b+core,fill=palette[2],outline='',tags='sparks')
            if radius>2:
                canvas.create_polygon(a,b-radius,a+core,b-core,a+radius*.8,b,
                                      a+core,b+core,a,b+radius,a-core,b+core,
                                      a-radius*.8,b,a-core,b-core,
                                      fill='#ffffff',outline='',tags='sparks')

RAIN_FADE=9.0

class RainTrail:
    """Let each earned band dissolve independently of the gameplay streak."""
    def __init__(self):
        self.last=[]

    def update(self,streak,now):
        active=max(0,min(7,streak-2))
        self.last[:active]=[now]*active
        while self.last and now-self.last[-1]>=RAIN_FADE:
            self.last.pop()
        return tuple(1-bloom(max(0,(now-t)/RAIN_FADE)) for t in self.last)

def rain(canvas,width,height,s,streak,now,intensity,layer=0,levels=()):
    """Add bands from both screen edges without relocating existing streams."""
    if streak<3 or not intensity:
        return
    glyphs='01ABCDEF79<>:+*#%/='
    colors=('#aaffda','#76f8ba','#53eaa4','#37d695','#25bd82',
            '#1aa578','#168765','#13795c','#13634e','#10503f')
    rng=random.Random(472+layer)
    font=('Consolas',-max(6,round(13*s)),'bold')
    # Anchor the first column to the viewport, independent of the HUD scale.
    margin=min(width*.02,max(4,-font[1]*.42))
    lanes=max(1,round(5*intensity))
    spacing=12*s
    for level in range(min(7,streak-2)):
        outer=margin if level==0 else width*(.03+.06*(level-1))
        inner=width*(.03+.06*level)
        alpha=levels[level] if levels else 1.
        gpu=hasattr(type(canvas),'rain_glyph')
        for lane in range(lanes):
            for side in (-1,1):
                fraction=(lane+rng.uniform(.15,.85))/lanes
                inset=margin if level==lane==0 else outer+(inner-outer)*fraction
                x=inset if side<0 else width-inset
                speed=rng.uniform(83,161)*s
                period=height
                head=(now*speed+rng.random()*period)%period
                seed=rng.randrange(len(glyphs))
                for k,color in enumerate(colors):
                    y=(head-k*spacing)%period
                    # Tk has no per-glyph opacity. Retire glyphs in stable order.
                    if not gpu and alpha<((seed*31+lane*17+k*47+side*11)%101+.5)/101:
                        continue
                    glyph=glyphs[(seed+k*7+int(now*5))%len(glyphs)]
                    if gpu:
                        canvas.rain_glyph(x,y,glyph,color,-font[1],alpha)
                        continue
                    canvas.create_text(x,y,text=glyph,font=font,fill=color,
                                       stipple='gray25' if k<3 and alpha>.55 else 'gray12',tags='rain')
