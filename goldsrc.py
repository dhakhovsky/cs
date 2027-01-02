"""GoldSrc protocol 5 POV demo reader and horizontal air-movement analysis."""
from collections import deque
import argparse
import json
import math
import os
from pathlib import Path
from dataclasses import dataclass
from struct import unpack_from, error as StructError
import time

@dataclass(frozen=True)
class State:
    t: float
    ground: bool
    vx: float
    vy: float
    vz: float
    yaw: float
    forward: float
    side: float
    ms: int
    maxspeed: float
    airaccel: float
    buttons: int
    xyz: tuple=()

    @property
    def speed(self):
        return math.hypot(self.vx,self.vy)

def air_step(vx,vy,yaw,forward,side,ms,maxspeed,airaccel,friction=1.0):
    """One flat, collision-free command. Optimize scalar speed, not route time."""
    raw=math.hypot(forward,side)
    speed=math.hypot(vx,vy)
    if min(raw,speed,ms,maxspeed,airaccel,friction)<=0:
        return None
    # GoldSrc positive sidemove points right. Positive yaw turns left.
    direction=math.radians(yaw)-math.atan2(side,forward)
    x,y=math.cos(direction),math.sin(direction)
    projection=vx*x+vy*y
    wish=min(raw,maxspeed)
    limit=min(30.,wish)
    budget=airaccel*wish*ms*.001*friction
    amount=max(0.,min(budget,limit-projection))
    nx,ny=vx+amount*x,vy+amount*y
    # Below the clipping boundary gain squared increases with projection.
    # In the clipped region it is limit^2 - projection^2.
    target=min(speed,max(0.,limit-budget))
    best=min(budget,limit-target)
    angle=lambda p: math.degrees(math.acos(max(-1.,min(1.,p/speed))))
    return dict(vx=nx,vy=ny,gain=math.hypot(nx,ny)-speed,
                best_gain=math.sqrt(speed*speed+best*(2*target+best))-speed,
                wish_angle=angle(projection),ideal_angle=angle(target))

def decode(buf,t):
    # Offsets relative to demo_info_t. ref_params starts at 4, cmd at
    # 236, movevars at 288. Ignore console text and network message payloads.
    inter,paused,spec,ground,water=unpack_from('<5i',buf,72)
    health=unpack_from('<i',buf,144)[0]
    if inter or paused or spec or health<=0 or water>=2 or ground < -1:
        return None
    vx,vy,vz=unpack_from('<3f',buf,92)
    xyz=unpack_from('<3f',buf,104)
    yaw=unpack_from('<f',buf,244)[0]
    forward,side=unpack_from('<2f',buf,252)
    maxspeed=unpack_from('<f',buf,296)[0]
    accel=unpack_from('<f',buf,308)[0]
    if not all(math.isfinite(x) and abs(x)<100000 for x in (t,vx,vy,vz,yaw,forward,side,maxspeed,accel,*xyz)):
        return None
    # POV ref_params.onground is a flag (0 air, 1 ground), not a movement entity index.
    return State(t,ground>0,vx,vy,vz,yaw,forward,side,buf[238],maxspeed,accel,
                 unpack_from('<H',buf,266)[0],xyz)

class Demo:
    def __init__(self):
        self.pos=544
        self.camera=None
        self.camera_at=self.camera_t=None
        self.motion=None
        self.movement=None
        self.fov=90.
        self.map_name=None
        self.viewport=None
    def read(self,f,limit=100000):
        f.seek(0)
        header=f.read(544)
        if len(header)<544:
            return
        if not any(header):
            return
        if header[:8]!=b'HLDEMO\0\0' or unpack_from('<I',header,8)[0]!=5:
            raise ValueError('Expected a GoldSrc protocol 5 POV demo')
        self.map_name=header[16:276].split(b'\0')[0].decode('ascii','replace')
        self.map_name=self.map_name.replace(chr(92),'/').split('/')[-1]
        if self.map_name.lower().endswith('.bsp'):
            self.map_name=self.map_name[:-4]
        end=unpack_from('<I',header,540)[0]
        f.seek(0,2)
        stop=min(end or f.tell(),f.tell())
        for _ in range(limit):
            if self.pos+9>stop:
                break
            f.seek(self.pos)
            kind,t,_=unpack_from('<BfI',f.read(9))
            fixed={0:468,1:468,2:0,3:64,4:32,5:0,6:84,7:8,8:8,9:4}.get(kind)
            if fixed is None:
                raise ValueError('Unknown frame type at byte '+str(self.pos))
            data=f.read(fixed)
            if len(data)<fixed:
                break
            extra=0
            if kind in (0,1,8,9):
                extra=unpack_from('<I',data,fixed-4)[0]
                if extra>16*1024*1024:
                    raise ValueError('Bad demo frame length')
                if kind==8:
                    extra+=16
            next_pos=self.pos+9+fixed+extra
            if next_pos>stop:
                break
            self.pos=next_pos
            if kind==1:
                state=decode(data,t)
                # ref_params_t can describe a pillarboxed viewport inside hl.exe.
                self.viewport=unpack_from('<4i',data,212)
                camera=unpack_from('<6f',data,4)
                if state and not any(camera[:3]):
                    offset=unpack_from('<3f',data,116)
                    camera=tuple(a+b for a,b in zip(state.xyz,offset))+unpack_from('<3f',data,240)
                previous=self.camera
                dt=t-self.camera_t if self.camera_t is not None else 0
                self.camera_at=time.monotonic()
                self.camera_t=t
                self.motion=None
                self.camera=camera if state and all(math.isfinite(v) and abs(v)<100000 for v in camera) else None
                if self.camera and previous and .002<=dt<=.05:
                    delta=[a-b for a,b in zip(camera,previous)]
                    delta[3:]=[(v+180)%360-180 for v in delta[3:]]
                    if max(map(abs,delta[:3]))<=900*dt and max(map(abs,delta[3:]))<=720*dt:
                        self.motion=tuple(v/dt for v in delta)
                self.movement=None
                if self.motion and state:
                    values=unpack_from('<8f',data,288)
                    params=(values[0],values[1],values[4],values[7])
                    limits=(5000,2000,100,100)
                    if all(0<=x<=limit for x,limit in zip(params,limits)):
                        self.movement=(state,*params)
                yield state
            elif kind==4:
                fov=unpack_from('<f',data,28)[0]
                self.fov=fov if 5<=fov<=150 else 90.
            elif kind in (2,5):
                self.motion=self.camera_at=self.camera_t=None
                self.fov=90.
                self.camera=None
                yield None

def penalty_check(before,after):
    """A signature of the standard speed clamp, never a server verdict."""
    try:
        maximum=float(os.getenv('CS_PLAYER_MAXSPEED','250'))
    except ValueError:
        return None
    if not 0<maximum<=2000:
        return None
    limit=1.2*maximum
    target=.8*limit
    gap=after.t-before.t
    if after.ground or after.vz<=0 or not 0<gap<=.055:
        return None
    ground=before.ground and abs(before.vz)<=10
    pressed=bool((before.buttons|after.buttons)&2)
    # Sparse POV samples may skip the ground frame or the jump bit.
    # Require a clear upward impulse for inferred launches.
    rebound=not before.ground and before.vz<=-120 and after.vz>=150
    if not (rebound or (ground and (pressed or (gap>.025001 and after.vz>=150)))):
        return None
    if before.speed<=limit or abs(after.speed-target)>5:
        return None
    if before.vx*after.vx+before.vy*after.vy < .98*before.speed*after.speed:
        return None
    return dict(estimated_rebound=rebound,gap_ms=round(gap*1000),demo_ms=round(after.t*1000),before=round(before.speed,2),
                after=round(after.speed,2),loss=round(before.speed-after.speed,2),
                assumed_limit=round(limit,2),expected_after=round(target,2))

class Analyzer:
    def __init__(self):
        self.reset()
        self.clear()
    def reset(self):
        self.prev=None
        self.window=deque()
        self.window_hits=0
        self.last_score=None
        self.air_turns=[]
        self.landed=None
        self.landing_speed=None
        self.takeoff=None
    def clear(self):
        self.speeds=[]
        self.hops=[]
        self.steps=[]
        self.tested=0
        self.possible=0
        self.penalties=[]
        self.completed_air=None
        self.air_pairs=self.air_samples=0
        self.air=0
        self.ground=0
    def add(self,s):
        p=self.prev
        if s is None:
            self.reset()
            return
        if p and s.t<p.t:
            self.reset()
            p=None
        # Keep the two-second window independent of poll and landing boundaries.
        while self.window and self.window[0][0]<=s.t-2:
            self.window_hits-=self.window.popleft()[1]
        if s.ground and p and not p.ground and 0<s.t-p.t<=.1:
            turns=[ok for t,ok in self.air_turns if t>=p.t-2]
            self.completed_air=dict(pairs=sum(turns),samples=len(turns))
        if s.ground or p is None or p.ground or not 0<s.t-p.t<=.1:
            self.air_turns=[]
        self.prev=s
        self.speeds.append(s.speed)
        self.ground+=int(s.ground)
        self.air+=int(not s.ground)
        if p is None or not 0<s.t-p.t<=.1:
            self.landed=self.takeoff=None
            return
        candidate=penalty_check(p,s)
        if candidate:
            self.penalties.append(candidate)
        if p.ground and not s.ground:
            if s.vz>0 and not (s.buttons|p.buttons)&2:
                self.possible+=1
            if s.vz>0 and (s.buttons|p.buttons)&2:
                wait=None if self.landed is None else round(1000*(s.t-self.landed))
                ground_delta=None if wait is None or wait>500 else round(s.speed-self.landing_speed,2)
                self.takeoff=(s.t,s.speed,wait,ground_delta)
            self.landed=None
        elif not p.ground and s.ground:
            self.landed=s.t
            self.landing_speed=s.speed
            if self.takeoff:
                start,speed,wait,ground_delta=self.takeoff
                if .12<s.t-start<2:
                    self.hops.append(dict(takeoff=round(speed,2),landing=round(s.speed,2),
                        delta=round(s.speed-speed,2),ground_delta=ground_delta,ground_before_ms=wait,air_ms=round(1000*(s.t-start))))
            self.takeoff=None
        elif not p.ground and not s.ground:
            # GoldSrc IN_MOVELEFT / IN_MOVERIGHT. Use the demo command
            # and yaw together, never mix buffered frames with live keys.
            key=s.buttons & (512|1024)
            turn=(s.yaw-p.yaw+180)%360-180
            if turn and abs(turn)<180 and ((key==512 and s.side<0) or (key==1024 and s.side>0)):
                ok=(key==512)==(turn>0)
                self.air_turns.append((s.t,ok))
                self.window.append((s.t,ok))
                self.window_hits+=int(ok)
                if len(self.window)>=12:
                    self.last_score=self.window_hits/len(self.window)
                self.air_samples+=1
                self.air_pairs+=int(ok)
            # Only the physics prediction needs exact single-command timing.
            if not (0<s.ms<=50 and abs((s.t-p.t)*1000-s.ms)<=1.5):
                return
            model=air_step(p.vx,p.vy,s.yaw,s.forward,s.side,s.ms,s.maxspeed,s.airaccel)
            if not model:
                return
            self.tested+=1
            # Reject commands misaligned with the demo, collisions, modified
            # movement and other effects the simple air model cannot explain.
            if math.hypot(s.vx-model['vx'],s.vy-model['vy'])<=.15:
                self.steps.append(model)
    def report(self):
        if not self.speeds:
            return None
        n=len(self.steps)
        r=dict(source='POV demo',unconfirmed_rises=self.possible,frames=len(self.speeds),air_frames=self.air,ground_frames=self.ground,
               last_speed=round(self.speeds[-1],2),peak_speed=round(max(self.speeds),2),
               hops=self.hops[-8:],tested=self.tested,matched=n)
        if self.completed_air is not None:
            r['completed_air']=self.completed_air
        if self.air_samples:
            r.update(air_pairs=self.air_pairs,air_samples=self.air_samples)
        if self.prev:
            r.update(demo_ms=round(self.prev.t*1000),grounded=self.prev.ground)
        if self.prev:
            r['eligible_turns']=len(self.window)
            if len(self.window)>=12:
                self.last_score=self.window_hits/len(self.window)
                r['air_match']=self.last_score
            if self.last_score is not None:
                r['last_air_match']=self.last_score
        if self.penalties:
            r['possible_penalties']=self.penalties
        if n>=5 and n>=.8*self.tested:
            errors=[m['wish_angle']-m['ideal_angle'] for m in self.steps]
            r['model']=dict(mean_angle_error_deg=round(sum(errors)/n,2),
                mean_abs_error_deg=round(sum(map(abs,errors))/n,2),
                ideal_wish_angle_deg=round(sum(m['ideal_angle'] for m in self.steps)/n,2),
                mean_possible_extra_ups_per_cmd=round(sum(max(0,m['best_gain']-m['gain']) for m in self.steps)/n,3))
        self.clear()
        return r

def advice(report):
    if not report:
        return
    if report.get('possible_penalties'):
        hit=report['possible_penalties'][-1]
        return f"Possible jump speed cap. Speed fell from {hit['before']:.0f} to {hit['after']:.0f}. Try slightly less speed before takeoff."
    hops=report['hops']
    if hops and hops[-1].get('ground_delta') is not None and hops[-1]['ground_delta'] < -5:
        return 'Speed dropped between landing and takeoff. Check your jump timing.'
    m=report.get('model')
    if m and m['mean_possible_extra_ups_per_cmd']>.1:
        error=m['mean_angle_error_deg']
        if abs(error)>2 and abs(error)>.7*m['mean_abs_error_deg']:
            change='Narrow' if error>0 else 'Widen'
            return change+' the angle between your movement input and travel direction slightly.'
    if hops:
        h=hops[-1]
        return 'Last sampled jump, {:.1f} units per second at takeoff, {:.1f} at landing.'.format(h['takeoff'],h['landing'])

class LiveDemo:
    """Tail only new gc_*.dem sessions in the running game's cstrike directory."""
    def __init__(self):
        self.since=self.resume=time.time()
        self.path=None
        self.blocked=None
        self.skip=True
    def pause(self):
        self.skip=True
        self.resume=time.time()
    def poll(self,folder,recorder=None,on_frame=None):
        if not folder:
            return
        try:
            paths=[p for p in Path(folder).glob('gc_*.dem') if p.is_file() and p.stat().st_mtime>=self.since]
            if not paths:
                return
            path=max(paths,key=lambda p:p.stat().st_mtime_ns)
            stat=path.stat()
            if self.blocked==path:
                return
            if self.path!=path or stat.st_size<self.parser.pos:
                self.path=path
                self.parser=Demo()
                if on_frame:
                    on_frame(None)
                self.analyzer=Analyzer()
                self.skip=getattr(stat,'st_birthtime',stat.st_ctime)<self.resume
                print('Physics: following',path.name,flush=True)
            with path.open('rb') as f:
                for state in self.parser.read(f,25000):
                    if not self.skip:
                        self.analyzer.add(state)
                        if on_frame:
                            on_frame(state)
                        if recorder and state is not None:
                            recorder.position(path,state)
            if self.skip:
                self.analyzer.reset()
                self.analyzer.clear()
                self.skip=self.parser.pos+65536<stat.st_size
                return
            return self.analyzer.report()
        except ValueError as err:
            self.blocked=self.path
            print('Physics unavailable:',err)
        except (OSError,StructError):
            return

def analyze(path):
    analysis=Analyzer()
    parser=Demo()
    with open(path,'rb') as f:
        while True:
            before=parser.pos
            for state in parser.read(f):
                analysis.add(state)
            if before==parser.pos:
                break
    report=analysis.report()
    if report is None:
        raise ValueError('No usable first-person player samples in this demo')
    return report

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('demo')
    print(json.dumps(analyze(cli.parse_args().demo),indent=2))
