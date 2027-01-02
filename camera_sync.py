"""Bounded view prediction for the external HUD. No input or game writes."""
from math import cos,sin,radians,hypot,isfinite
from struct import unpack_from
from goldsrc import air_step

def dot(a,b):
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]

class Hull:
    """GoldSrc BSP30 world clipnodes, already expanded for the player."""
    def __init__(self,planes,nodes,models):
        self.planes=bytes(planes)
        self.nodes=bytes(nodes)
        self.heads=unpack_from('<3i',models,40)

    def trace(self,a,b,duck):
        # Walk crossed leaves in near-to-far order. Carry the last entry
        # plane through child branches for sliding against a solid leaf.
        stack=[(self.heads[2 if duck else 0],0.,1.,None)]
        for _ in range(512):
            if not stack:
                return 1.,None
            node,lo,hi,normal=stack.pop()
            if node==-2:
                return lo,normal
            if node<0:
                continue
            if node>=len(self.nodes)//8:
                break
            plane,front,back=unpack_from('<Ihh',self.nodes,8*node)
            if plane>=len(self.planes)//20:
                break
            x,y,z,d=unpack_from('<4f',self.planes,20*plane)
            n=(x,y,z)
            start=dot(a,n)-d
            step=dot(b,n)-d-start
            u,v=start+lo*step,start+hi*step
            if not isfinite(u+v):
                break
            if (u>=0)==(v>=0):
                stack.append((front if u>=0 else back,lo,hi,normal))
            else:
                mid=max(lo,min(hi,-start/step))
                if u<0:
                    front,back=back,front
                    n=(-x,-y,-z)
                stack.append((back,mid,hi,n))
                stack.append((front,lo,mid,normal))
        return 0.,None  # invalid or cyclic map data

    def move(self,pos,velocity,dt,duck):
        grounded=False
        for _ in range(3):
            end=tuple(x+v*dt for x,v in zip(pos,velocity))
            frac,n=self.trace(pos,end,duck)
            if frac>=1:
                return end,velocity,grounded
            if n is None:
                return pos,(0.,0.,0.),grounded
            pos=tuple(x+v*dt*frac+.015625*k for x,v,k in zip(pos,velocity,n))
            inward=min(0.,dot(velocity,n))
            velocity=tuple(v-inward*k for v,k in zip(velocity,n))
            grounded |= n[2]>.7
            dt*=1-frac
        return pos,velocity,grounded

def predict(view,packet,history,at,now,lag,hull):
    state,gravity,stop,accel,friction=packet
    # Never integrate from a prior estimate. A teleport, a stale camera or
    # an unavailable hull must not generate a speculative displacement.
    if not hull or now-at>.20 or not state.xyz:
        return view
    duration=min(.080,max(0.,now-at+lag))
    if not duration or not 0<state.maxspeed<=2000:
        return view
    pos=state.xyz
    vx,vy,vz=state.vx,state.vy,state.vz
    if max(abs(vx),abs(vy),abs(vz))>1200:
        return view
    ground=state.ground
    duck=view[2]-pos[2]<20
    t=now-duration
    idx=0
    while now-t>1e-7:
        dt=min(.010,now-t)
        t+=dt
        while idx+1<len(history) and history[idx+1][0]<=t:
            idx+=1
        forward,side,yaw=state.forward,state.side,state.yaw
        if history and history[idx][0]<=t:
            _,f,s,remaining=history[idx]
            forward,side=f*state.maxspeed,s*state.maxspeed
            yaw=view[4]+remaining
        if ground:
            speed=hypot(vx,vy)
            if speed:
                decay=max(0.,1-max(speed,stop)*friction*dt/speed)
                vx*=decay
                vy*=decay
            wish=hypot(forward,side)
            if wish:
                a=radians(yaw)
                x=(cos(a)*forward+sin(a)*side)/wish
                y=(sin(a)*forward-cos(a)*side)/wish
                wish=min(wish,state.maxspeed)
                gain=min(wish*accel*dt,max(0.,wish-vx*x-vy*y))
                vx+=gain*x
                vy+=gain*y
            vz=0.
        else:
            result=air_step(vx,vy,yaw,forward,side,dt*1000,state.maxspeed,state.airaccel)
            if result:
                vx,vy=result['vx'],result['vy']
            vz-=gravity*dt*.5
        pos,(vx,vy,vz),landed=hull.move(pos,(vx,vy,vz),dt,duck)
        if not ground:
            ground=landed
            if not ground:
                vz-=gravity*dt*.5
    return tuple(view[i]+pos[i]-state.xyz[i] for i in range(3))+view[3:]

class PositionLock:
    """Acquire from independent camera samples, never from repeated polls."""
    def __init__(self):
        self.last=None
        self.anchor=None
        self.locked=False
        self.count=0

    def progress(self):
        if self.locked:
            return 100
        if not self.anchor:
            return 0
        seconds=min(self.last[i]-self.anchor[i] for i in (1,2))
        return max(0,min(99,int(seconds*500),50*(self.count-1)))

    def update(self,key,at,t,eye):
        if self.last:
            old_key,old_at,old_t,old_eye=self.last
            if old_key==key and at==old_at:
                return self.locked
            dt=t-old_t
            shift=hypot(*(a-b for a,b in zip(eye[:3],old_eye[:3])))
            if (key!=old_key or dt<0 or dt>1 or at-old_at>1 or
                    shift>max(64.,1200*dt)):
                self.__init__()
        self.last=(key,at,t,eye)
        if self.locked:
            return True
        if self.anchor:
            _,start,stamp,pos=self.anchor
            if hypot(*(a-b for a,b in zip(eye[:3],pos[:3])))>.5:
                self.anchor=None
        if not self.anchor:
            self.anchor=self.last
            self.count=1
        else:
            self.count+=1
            self.locked=self.count>=3 and min(at-start,t-stamp)>=.20
        return self.locked
