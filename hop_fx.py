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

FIRE_TIME=.76

def fireworks(canvas,width,height,clear,delta,age,intensity,seed):
    """Staggered, transparent starbursts across the client area."""
    if not 0<=age<FIRE_TIME or not intensity or delta<=0:
        return
    power=strength(delta)*intensity
    rng=random.Random(seed)
    short=min(width,height)
    palettes=(('#74ffdf','#43cfff','#efffff'),('#ffd375','#ff907d','#fff8cc'),
              ('#ab91ff','#ff9de4','#f0eaff'))
    for j,(fx,fy) in enumerate(((.18,.36),(.82,.4),(.47,.16),(.65,.81),(.22,.79),(.91,.72))):
        x=width*(fx+rng.uniform(-.04,.04))
        y=height*(fy+rng.uniform(-.04,.04))
        delay=j*.038
        u=(age-delay)/(FIRE_TIME-delay)
        palette=palettes[(j+seed)%3]
        for k in range(10+round(22*power)):
            angle=rng.random()*math.tau
            distance=short*(.13*intensity+.30*power)*rng.uniform(.46,1.)
            lifetime=rng.uniform(.68,1.)
            if not 0<=u<lifetime:
                continue
            v=u/lifetime
            def point(t):
                r=distance*(1-(1-t)**3)
                return (x+r*math.cos(angle),y+r*math.sin(angle)+short*.12*t*t)
            head=point(v)
            tail=point(max(0,v-.08))
            # Reject the whole segment if its bounding box touches the safe disc.
            dx=max(0,min(head[0],tail[0])-width/2,width/2-max(head[0],tail[0]))
            dy=max(0,min(head[1],tail[1])-height/2,height/2-max(head[1],tail[1]))
            if dx*dx+dy*dy<(clear+8)**2:
                continue
            w=max(1,min(6,short/900*(1+3*power)*(1-v)))
            canvas.create_line(*tail,*head,fill=palette[k%2],width=w,
                               stipple='gray50' if v<.58 else 'gray25',tags='sparks')
            if k%3==0 and v<.8:
                a,b=head
                canvas.create_oval(a-w,b-w,a+w,b+w,fill=palette[2],outline='',tags='sparks')
