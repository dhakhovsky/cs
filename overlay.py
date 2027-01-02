"""Local, independent CS 1.6 HUD. F6 show/hide, F9 exit, F10 move."""
from collections import deque
import ctypes as C
from ctypes import wintypes as W
import multiprocessing as mp
import os
import sys
import queue
import pickle
import hop_fx
import hud_tasks
import evolving
import steering
from camera_sync import PositionLock
import lettering
import harmony
import time
from game_copilot import Windows, KEYS

GREEN='#60ebbe'
AMBER='#ffca70'
RED='#ff928a'
TEXT='#eff6ff'
MUTED='#a4b7c9'
BG='#101c2b'
CORNERS=('center','top-right','bottom-right','bottom-left','top-left')

def position(rect,w,h,corner):
    l,t,r,b=rect
    if corner=="center":
        return (l+r-w)//2,(t+b-h)//2
    return (max(l,r-w-16) if corner.endswith('right') else l+16,
            max(t,b-h-16) if corner.startswith('bottom') else t+16)

class Dashboard:
    def __init__(self):
        self.jump=os.getenv("CS_JUMP","up")
        self.wall_disabled=os.getenv("CS_WALL_RAIN","1")=="0"
        self.jump_at=None
        self.sounded_at=-100
        self.input_at=-100
        self.input_chain=0
        self.preview_fire=None
        self.next_preview=0
        self.best=0
        self.best_chain=0
        self.reset()

    def reset(self):
        self.effect=None
        self.wall_view=None
        self.turns=steering.CameraTurns()
        self.movement=None
        self.commands=deque(maxlen=64)
        self.lock=PositionLock()
        self.issue=None
        self.rain_trail=hop_fx.RainTrail()
        self.fire=deque(maxlen=1)
        self.next_fire=0
        self.cap=None
        self.completed=None
        self.saved_score=None
        self.last_progress=0
        self.steering=steering.Steering()
        self.gesture=harmony.Gesture()
        self.halo=None
        self.mouse=deque()
        self.gains=deque(maxlen=8)
        self.latest=self.last_hop=self.last_model=None
        self.updated=self.landed=self.modeled=-100
        self.chain=0
        self.keys=()

    def burst(self,now,net):
        if net>0 and now>=self.next_fire:
            self.fire.append((now,net))
            self.next_fire=now+hop_fx.FIRE_GAP

    def inputs(self,t,keys,x,y,w,audio=None,volume=0):
        pressed=[side for key,side in (('A',-1),('D',1)) if key in keys and key not in self.keys]
        if audio and len(pressed)==1:
            audio.gesture(pressed[0],volume)
        if ((self.jump=='up' and w>0) or (self.jump=='down' and w<0) or
                (self.jump=='space' and 'space' in keys and 'space' not in self.keys)):
            self.jump_at=t
            # One musical onset per wheel burst, never infer UPS or a landing.
            if audio and volume and t-self.sounded_at>=.30:
                self.sounded_at=t
                audio.play(None if t-self.updated<2 else 'input',volume)
            if t-self.updated>=2 and t-self.input_at>=.30:
                self.input_chain=self.input_chain+1 if t-self.input_at<.95 else 1
                self.input_at=t
                if t>=self.next_preview:
                    self.preview_fire=t
                    self.next_preview=t+hop_fx.FIRE_GAP
        self.commands.append((t,int('W' in keys)-int('S' in keys),int('D' in keys)-int('A' in keys),x))
        self.turns.add(t,x,y)
        self.steering.add(t,keys,x,y)
        event=self.gesture.update(t,self.steering.key,self.steering.motion)
        if event:
            self.halo=(t,event)
        self.keys=keys
        self.mouse.append((t,x,y,w))
        while self.mouse and self.mouse[0][0]<t-.12:
            self.mouse.popleft()
        return event

    def report(self,t,r):
        if not r:
            return
        if 'completed_air' in r:
            self.completed=(t,r['completed_air'])
        self.saved_score=r.get('air_match',r.get('last_air_match',self.saved_score))
        if r.get('eligible_turns'):
            self.last_progress=r['eligible_turns']
        if r.get('possible_penalties'):
            self.cap=(t,r['possible_penalties'][-1])
        self.preview_fire=None
        self.input_chain=0
        self.latest=r
        self.updated=t
        self.best=max(self.best,r['peak_speed'])
        if r.get('model'):
            self.last_model=r['model']
            self.modeled=t
        for h in r['hops']:
            gap=h['ground_before_ms']
            self.chain=self.chain+1 if gap is not None and gap<=120 else 1
            self.best_chain=max(self.chain,self.best_chain)
            self.last_hop=h
            self.landed=t
            self.gains.append(h['delta'])
            # If the game flushes several hops together, only cue the newest.
            self.effect=(t,h['delta']) if hop_fx.strength(h['delta']) else None

    def view(self,t):
        live=t-self.updated<2
        retained=self.latest is not None and not live
        hop=self.last_hop if retained or (live and t-self.landed<4) else None
        m=self.last_model if self.latest and self.updated-self.modeled<2 else None
        ratio=self.latest.get('air_match') if live else None
        x,y,w=(sum(row[i] for row in self.mouse) for i in [1,2,3])
        metrics=[]
        def add(label,val,color=TEXT):
            metrics.append((label,val,color))
        count=self.latest.get('eligible_turns',0) if live else 0
        if ratio is not None:
            add('Air A/D · 2s',f'{ratio:.0%}',GREEN if ratio>=.9 else AMBER)
        elif count:
            add('Air A/D · 2s',f'{count}/12',MUTED)
        elif self.saved_score is not None:
            add('Air A/D · 2s',f'{self.saved_score:.0%} last',MUTED)
        elif self.last_progress:
            add('Air A/D · 2s',f'{self.last_progress}/12 last',MUTED)
        else:
            add('Air A/D · 2s','0/12' if live else '—',MUTED)
        if self.completed:
            last=self.completed[1]
            n=last['samples']
            if n>=12:
                score=last['pairs']/n
                add('Last air A/D',f'{score:.0%}',GREEN if score>=.9 else AMBER)
            else:
                add('Last air A/D',f'{n}/12 turns',MUTED)
        cue='Turn left with A, right with D.'
        if ratio is not None and ratio<.7:
            cue='Match your key to each turn.'
        elif ratio is not None:
            cue='Keep the turns smooth.'
        if self.latest is None:
            add('Speed','—',MUTED)
        else:
            add('Speed',f"{self.latest['last_speed']:.1f} UPS")
            if hop:
                gain=hop['delta']
                add('Air change',f'{gain:+.1f} UPS',GREEN if gain>0 else RED if gain<0 else TEXT)
                gap=hop['ground_before_ms']
                add('Ground before',f'{gap} ms' if gap is not None else '—')
                add('Chain / best',f'{self.chain} / {self.best_chain}')
                if gain<0:
                    cue='Lost speed during the hop.'
                elif gain>0:
                    cue='Gained speed during the hop.'
                if (hop.get('ground_delta') or 0)<-5:
                    cue='Lost speed before takeoff.'
            if m:
                goal=m['ideal_wish_angle_deg']
                error=m['mean_angle_error_deg']
                consistent=abs(error)>2 and abs(error)>.7*m['mean_abs_error_deg']
                add('Input / ideal',f'{goal+error:.1f}° / {goal:.1f}°',AMBER if consistent else TEXT)
                if consistent and m['mean_possible_extra_ups_per_cmd']>.1:
                    cue='Input angle too wide.' if error>0 else 'Input angle too narrow.'
        if self.best:
            add('Session peak',f'{self.best:.1f} UPS',GREEN)
        if live and self.issue:
            cue=self.issue
            metrics=[(name,value,AMBER if color==GREEN and name!='Session peak' else color)
                     for name,value,color in metrics]
        if retained:
            cue='Last demo readings · waiting for new data'
        if live and self.cap and t-self.cap[0]<1.2:
            hit=self.cap[1]
            cue=f"Possible speed cap  {hit['before']:.0f} → {hit['after']:.0f} UPS"
        effect=None
        if live and self.effect and 0<=t-self.effect[0]<hop_fx.DURATION:
            effect=self.effect
        fire=[f for f in self.fire if 0<=t-f[0]<hop_fx.FIRE_TIME]
        if not live and self.preview_fire is not None and t-self.preview_fire<hop_fx.FIRE_TIME:
            # Fixed decorative strength, separate from measured gain events.
            fire=[(self.preview_fire,.40*hop_fx.LIMIT)]
        age=t-self.jump_at if self.jump_at is not None else None
        steer=self.steering.view(t)
        speed=self.latest['last_speed'] if live and self.latest else None
        motion=(self.steering.x**2+self.steering.y**2)**.5 if self.steering.path and t-self.steering.path[-1][0]<=.04 else 0
        steer['needle']=steering.needle_length(speed,motion)
        return dict(jump_age=age if age is not None and 0<=age<.32 else None,fire=fire,halo=self.halo if self.halo and t-self.halo[0]<.36 else None,steer=steer,effect=effect,source='DEMO + INPUT' if live else 'LAST DEMO' if retained else 'INPUT ONLY',metrics=metrics,
                    keys=self.keys,mouse=(x,y,w),cue=cue,gains=list(self.gains) if self.latest else [])

def dpi():
    u=C.WinDLL('user32')
    u.SetProcessDpiAwarenessContext(C.c_void_p(-4))
    return u

def hud_scale(width,height,zoom):
    return min(zoom*max(1,height/900), (width-32)/640, (height-32)/320)

def opacity(value,taps):
    return max(.2,min(1,round(value+.1*((33 in taps)-(34 in taps)),2)))

def layout(rect,corner,zoom,recap):
    l,t,r,b=rect
    s=hud_scale(r-l,b-t,zoom)
    if corner=='center':
        # Keep the crosshair fixed even when the bottom recap opens.
        s=min(s,(r-l-32)/800,(b-t-32)/784)
        width,height=800,640
    else:
        if recap:
            s=min(s,(b-t-32)/392)
            rect=(l,t,r,b-round(72*s))
        width,height=640,320
    width,height=round(width*s),round(height*s)
    x,y=position(rect,width,height,corner)
    return s,x,y,width,height

def draw(canvas,data,s,center=False):
    def label_steer(x,y,value,color=TEXT,size=15):
        style=dict(text=value,font=('Segoe UI Black' if size>=17 else 'Segoe UI',-round(size*s),'bold'))
        canvas.create_text(x*s+1,y*s+1,fill='#030609',**style)
        canvas.create_text(x*s,y*s,fill=color,**style)
    canvas.delete('all')
    dx=80 if center else 0
    gap=320 if center else 0
    # Draw upper instruments in their original coordinates, then center
    # them horizontally. Only the trace and coaching text move down.
    steering.paint_disc(canvas,s,data['steer'])
    age=data.get('jump_age')
    if age is not None:
        # Behind the steering needle, inside the center disc.
        radius=6+25*(1-(1-min(1,age/.085))**3)
        fade=min(1,(.32-age)/.235)
        for i in range(24,0,-1):
            r=radius*i/24
            light=fade*(1-(i-1)/24)**1.5
            shade=round(105+150*light)
            pattern='' if light>.6 else 'gray75' if light>.38 else 'gray50' if light>.18 else 'gray25' if light>.07 else 'gray12'
            if light>.015:
                canvas.create_oval((320-r)*s,(steering.DIAL_Y-steering.TILT*r)*s,(320+r)*s,(steering.DIAL_Y+steering.TILT*r)*s,
                                   fill='#'+f'{shade:02x}'*3,outline='',stipple=pattern)
    steering.paint(canvas,label_steer,s,data['steer'],data['keys'],gap)
    if center:
        canvas.move('all',dx*s,0)
    def label(x,y,value,color=TEXT,size=15):
        label_steer(x+dx,y,value,color,size)
    metrics={name:(value,color) for name,value,color in data['metrics']}
    def stat(name,x,y,size=22):
        if name in metrics:
            value,color=metrics[name]
            caption='\u2009'.join(name.upper())
            label(x,y,caption,'#c8dbe6',12)
            lettering.figures(canvas,x+dx,y+22,value,color,size,s,label_steer)
    stat('Speed',155,8,28)
    left,right=(42,598) if center else (114,526)
    row=78 if center else 53
    first=189 if center else 88
    last=first+3*row
    stat('Air change',right,last)
    for x,names in [(left,['Air A/D · 2s','Input / ideal','Ground before']),
                    (right,['Chain / best','Session peak'])]:
        for i,name in enumerate(names):
            stat(name,x,first+i*row)
    stat('Last air A/D',left,last)
    label(right,first+2*row,data['source']+'  ·  '+data.get('renderer','TK'),GREEN,13)
    if data['gains']:
        peak=max(1,max(map(abs,data['gains'])))
        for i,v in enumerate(reversed(data['gains'])):
            edge=dx+right+64-i*17
            base=first+2*row+26
            canvas.create_rectangle((edge-12)*s,base*s,edge*s,(base-14*v/peak)*s,
                                    fill=GREEN if v>=0 else RED,outline='')
    elif data['source']=='INPUT ONLY':
        label(right,first+2*row+22,'Record demo for UPS',TEXT,12)
    if data.get('opacity_hint'):
        label(320,308+gap,data['opacity_hint'],TEXT,13)

def draw_recap(canvas,recap,width,height,s):
    for key,offset,size,color in [('stats',46,17,GREEN),('cue',20,16,TEXT)]:
        item=canvas.create_text(width/2,height-12-offset*s,text=recap[key],fill=color,
                                font=('Segoe UI Black' if size>=17 else 'Segoe UI',-round(size*s),'bold'))
        a,_,z,_=canvas.bbox(item)
        if z-a>620*s:
            pixels=max(1,int(size*s*620*s/(z-a)))
            canvas.itemconfigure(item,font=('Segoe UI',-pixels,'bold'))

def render(messages,heartbeat):
    dpi()
    import dx11
    dx11.render(messages,layout,draw,heartbeat)

def render_tk(messages):
    import tkinter as tk
    u=dpi()
    root=tk.Tk()
    def layer(window,alpha):
        window.withdraw()
        window.overrideredirect(True)
        window.attributes('-topmost',True)
        window.configure(bg=BG)
        window.attributes('-transparentcolor',BG)
        canvas=tk.Canvas(window,bg=BG,highlightthickness=0,bd=0)
        canvas.pack(fill='both',expand=True)
        window.geometry('1x1+0+0')
        window.attributes('-alpha',alpha)
        window.deiconify()
        window.update_idletasks()
        u.GetParent.restype=W.HWND
        hwnd=W.HWND(u.GetParent(W.HWND(window.winfo_id())))
        # Layered + transparent routes clicks through. Never activate or appear in Alt-Tab.
        flags=0x80000|0x20|0x08000000|0x80
        u.SetWindowLongW(hwnd,-20,u.GetWindowLongW(hwnd,-20)|flags)
        if not hwnd or u.GetWindowLongW(hwnd,-20)&flags!=flags:
            window.destroy()
            raise RuntimeError('Unable to set click-through styles')
        u.ShowWindow(hwnd,0)

        return canvas,hwnd

    canvas,hwnd=layer(root,.6)
    mist=tk.Toplevel(root)
    sparks,fx_handle=layer(mist,.065)
    applied=None
    fx_rect=None
    def hide():
        nonlocal fx_rect
        u.ShowWindow(hwnd,0)
        u.ShowWindow(fx_handle,0)
        fx_rect=None

    last=time.monotonic()
    restore_at=0
    previous=None
    while mp.parent_process().is_alive():
        root.update()
        try:
            message=messages.get(timeout=.04)
        except queue.Empty:
            if time.monotonic()-last>1:
                hide()
                previous=None
            continue
        # Skip superseded snapshots if Tk fell behind.
        try:
            while message is not None:
                message=messages.get_nowait()
        except queue.Empty:
            pass
        last=time.monotonic()
        if message is None:
            break
        if not message:
            hide()
            previous=None
            continue
        rect,corner,data=message
        if applied!=data['alpha']:
            applied=data['alpha']
            root.attributes('-alpha',applied)
        l,t,r,b=rect
        recap=data.get('summary')
        s,x,y,width,height=layout(rect,corner,data['zoom'],recap)
        if s<.4:
            hide()
            previous=None
            continue
        left,top=x,y
        fire=data.get('fire') if data['intensity'] else None
        rain=data.get("rain",0) if data["intensity"] else 0
        if rain:
            left,top,width,height=l,t,r-l,b-t
        elif recap:
            left,width,height=l,r-l,b-y
        geometry=(left,top,width,height)
        if previous!=geometry:
            root.geometry(f'{width}x{height}')
            root.update_idletasks()
        if previous!=geometry or last>=restore_at:
            restore_at=last+1
            u.SetWindowPos(hwnd,W.HWND(-1),left,top,width,height,0x50)
            previous=geometry
        draw(canvas,data,s,corner=="center")
        if rain or recap:
            canvas.move('all',x-left,y-top)
        if fire:
            sparks.delete('all')
            for at,net in fire:
                mist.attributes("-alpha",hop_fx.fire_alpha(last-at))
                hop_fx.fireworks(sparks,r-l,b-t,net,last-at,data['intensity'],int(at*1000))
            if fx_rect!=rect:
                mist.geometry(f'{r-l}x{b-t}')
                mist.update_idletasks()
                u.SetWindowPos(fx_handle,hwnd,l,t,r-l,b-t,0x50)
                fx_rect=rect
        elif fx_rect is not None:
            u.ShowWindow(fx_handle,0)
            fx_rect=None
        if rain:
            hop_fx.rain(canvas,width,height,s,rain,last,data['intensity'],levels=data.get('rain_levels',()))
            canvas.tag_lower('rain')
        if recap:
            draw_recap(canvas,recap,width,height,s)
    root.destroy()

def game_rect(rect,viewport):
    """Keep the effects inside a centered game view on wide monitors."""
    if not viewport:
        return rect
    l,t,r,b=rect
    x,y,w,h=viewport
    width,height=r-l,b-t
    if not (320<=w<=16384 and 240<=h<=16384 and 1<=w/h<=4 and width>0 and height>0):
        return rect
    if x>=0 and y>=0 and abs(2*x+w-width)<=2 and abs(2*y+h-height)<=2:
        return l+x,t+y,l+x+w,t+y+h
    if width/height>2.4 and w/h<2.1:
        # On some displays the recorded view uses unscaled game coordinates.
        size=round(height*w/h)
        left=l+(width-size)//2
        return left,t,left+size,b
    return rect

def prefer_gpu():
    return os.getenv('CS_RENDERER','dx11').strip().lower()!='tk'

def bounds(win):
    rect=W.RECT()
    point=W.POINT()
    hwnd=W.HWND(win.target)
    if not win.u.GetClientRect(hwnd,C.byref(rect)) or not win.u.ClientToScreen(hwnd,C.byref(point)):
        return (0,0,0,0)
    return point.x,point.y,point.x+rect.right,point.y+rect.bottom

def refresh_demo(panel,demo,folder,now,tracker=None,audio=None,volume=0):
    try:
        previous=getattr(demo,'parser',None)
        report=demo.poll(folder,on_frame=tracker.add) if tracker else demo.poll(folder)
        if previous is not getattr(demo,'parser',None):
            panel.reset()
        panel.report(now,report)
        parser=getattr(demo,'parser',None)
        if report and folder and getattr(parser,'camera',None):
            panel.wall_view=((str(folder),parser.map_name),parser.camera,
                             getattr(parser,'camera_at',now),getattr(parser,'motion',None),
                             getattr(parser,'fov',90.))
            panel.movement=getattr(parser,"movement",None)
            was_locked=panel.lock.locked
            panel.lock.update(panel.wall_view[0],panel.wall_view[2],
                              getattr(parser,'camera_t',now),parser.camera)
            if was_locked and not panel.lock.locked:
                panel.turns=steering.CameraTurns()
                panel.commands.clear()
            panel.turns.observe(panel.wall_view)
        elif report:
            panel.wall_view=None
            panel.lock=PositionLock()
        if audio and report:
            for _ in report.get('possible_penalties',[]):
                audio.cut(volume)
        if tracker:
            panel.issue=tracker.runs.issue
        if tracker and tracker.cues:
            for cue in tracker.cues:
                if cue is not None:
                    panel.burst(now,cue[1])
            if audio:
                for cue in tracker.cues:
                    if cue is None and now-panel.sounded_at<.4:
                        continue
                    audio.play(cue,volume)
            tracker.cues.clear()
        if tracker and tracker.events:
            panel.effect=(now,tracker.events[-1])
            tracker.events.clear()
        return 0 if panel.wall_view and not panel.wall_disabled else .025 if report else .10
    except Exception as error:
        print('HUD demo error:',repr(error),flush=True)
        panel.reset()
        demo.pause()
        return 2

def live_view(panel,tracker,now,gpu,**settings):
    rain=tracker.runs.rain(now)
    if now-panel.updated>=2:
        rain=panel.input_chain if now-panel.input_at<.95 else 0
    enabled=settings.get('intensity',1)>0
    levels=panel.rain_trail.update(rain if enabled else 0,now)
    # Keep an outer pair even when a wall is unavailable or out of view.
    if enabled:
        levels=(max(.8,levels[0] if levels else 0),)+levels[1:]
    else:
        levels=()
    wall_view=panel.wall_view if gpu and enabled and not panel.wall_disabled and now-panel.updated<.35 else None
    prediction=None
    if wall_view and len(wall_view)==5 and os.getenv('CS_CAMERA_PREDICT','1')!='0':
        wall_view=panel.turns.adjust(wall_view,now)
        if panel.movement:
            history=[]
            remaining=0.
            for t,f,s,x in reversed(panel.commands):
                if now-t>.12:
                    break
                history.append((t,f,s,remaining))
                remaining+=x*panel.turns.gain
            prediction=(panel.movement,history[::-1],panel.turns.lag if panel.turns.gain else 0.)
    return dict(panel.view(now),lock_progress=panel.lock.progress(),
                turn_calibrated=bool(panel.turns.gain),position_locked=panel.lock.locked,prediction=prediction,wall_view=wall_view,renderer='DX11' if gpu else 'TK',
                rain=len(levels)+2 if levels else 0,rain_levels=levels,**settings)

class LatestFrame:
    """Private, inherited shared memory. Only the sampler publishes snapshots."""
    def __init__(self,ctx=mp):
        self.data=ctx.RawArray('B',262144)
        self.size=ctx.RawValue('I',0)
        self.lock=ctx.Lock()

    def put_nowait(self,value):
        raw=pickle.dumps(value,protocol=5)
        if len(raw)>len(self.data) or not self.lock.acquire(False):
            raise queue.Full
        try:
            C.memmove(self.data,raw,len(raw))
            self.size.value=len(raw)
        finally:
            self.lock.release()

    def get_nowait(self):
        if not self.size.value or not self.lock.acquire(False):
            raise queue.Empty
        try:
            raw=C.string_at(self.data,self.size.value)
            self.size.value=0
        finally:
            self.lock.release()
        return pickle.loads(raw)

    def get(self,timeout):
        deadline=time.monotonic()+timeout
        while True:
            try:
                return self.get_nowait()
            except queue.Empty:
                if time.monotonic()>=deadline:
                    raise
                time.sleep(.003)


def start_display(gpu):
    messages=LatestFrame()
    heartbeat=mp.RawValue('d',time.monotonic())
    args=(messages,heartbeat) if gpu else (messages,)
    child=mp.Process(target=render if gpu else render_tk,args=args,daemon=True)
    child.start()
    print('Starting HUD', 'DX11' if gpu else 'TK', '| F11 switches renderer',flush=True)
    return messages,child,heartbeat

def stop_display(messages,child):
    if child.is_alive():
        try:
            messages.put_nowait(None)
        except queue.Full:
            pass
        child.join(.25)
        if child.is_alive():
            child.terminate()
            child.join(.5)

def stalled(gpu,active,now,started,last_frame):
    return gpu and active and now-max(started,last_frame)>3

def run():
    dpi()
    win=Windows(capture=False)
    demo=hud_tasks.DemoTask()
    panel=Dashboard()
    gpu=prefer_gpu()
    messages,child,heartbeat=start_display(gpu)
    started=time.monotonic()
    stream='--hud-stream' in sys.argv
    enabled=True
    visible=False
    corner=os.getenv('CS_HUD_CORNER',CORNERS[0])
    if corner not in CORNERS:
        corner=CORNERS[0]
    try:
        alpha=opacity(float(os.getenv('CS_HUD_ALPHA','.60')),set())
    except ValueError:
        alpha=.60
    try:
        zoom=max(.6,min(2,float(os.getenv('CS_HUD_SCALE','1'))))
    except ValueError:
        zoom=1
    audio=hud_tasks.AudioTask()
    log=hud_tasks.LogTask() if stream else None
    last_recap=None
    tracker=evolving.Landings()
    volume=hop_fx.setting('CS_FX_VOLUME',.75)
    intensity=hop_fx.setting('CS_FX_VISUAL',1.)
    fx_hint=hint_until=0
    held=set()
    refresh=read=next_log=health=0
    print('Overlay ready | F2 sound | F3 effects | F6 hide/show | F10 move | PgUp/PgDn opacity | Home/End size | F9 exit | Focus CS',flush=True)
    try:
        while True:
            now=time.monotonic()
            if now>=health:
                health=now+2
                if not demo.worker.is_alive():
                    print('Restarting HUD demo worker',flush=True)
                    demo.close()
                    demo=hud_tasks.DemoTask()
                    panel.reset()
                    tracker=evolving.Landings()
                    read=0
                if not audio.worker.is_alive():
                    print('Restarting HUD audio worker',flush=True)
                    audio.close()
                    audio=hud_tasks.AudioTask()
            focused=win.focused()
            pressed={key for key in (33,34,35,36,113,114,117,120,121,122) if focused and win.down(key)}
            if 120 in pressed:
                return
            if not focused or not enabled or not visible:
                started=now
            failed=not child.is_alive() or stalled(gpu,focused and enabled,now,started,heartbeat.value)
            if failed or 122 in pressed-held:
                if failed and not gpu:
                    raise RuntimeError('HUD fallback closed. Check Python tkinter.')
                if failed:
                    print('DX11 stopped presenting. Restoring TK HUD.',flush=True)
                stop_display(messages,child)
                gpu=not gpu
                messages,child,heartbeat=start_display(gpu)
                started=time.monotonic()
                enabled=True
                refresh=0
            if 117 in pressed-held:
                enabled=not enabled
            if 121 in pressed-held:
                corner=CORNERS[(CORNERS.index(corner)+1)%len(CORNERS)]
            if enabled and (pressed-held)&{33,34}:
                alpha=opacity(alpha,pressed-held)
                hint_until=now+1.5
            if enabled and (pressed-held)&{35,36}:
                taps=pressed-held
                zoom=max(.6,min(2,round(zoom+.1*((36 in taps)-(35 in taps)),2)))
                hint_until=now+1.5
            if enabled and (pressed-held)&{113,114}:
                if 113 in pressed-held:
                    volume=0 if volume>=1 else min(1.,volume+.25)
                    audio.send('volume',volume)
                    if not volume: audio.mute()
                if 114 in pressed-held:
                    intensity=0 if intensity>=1 else min(1.,intensity+.25)
                fx_hint=now+1.5
            held=pressed
            active=focused and enabled
            if active!=visible:
                visible=active
                audio.mute()
                tracker=evolving.Landings()
                panel.issue=None
                panel.wall_view=None
                panel.effect=None
                panel.fire.clear()
                panel.rain_trail=hop_fx.RainTrail()
                panel.jump_at=None
                panel.preview_fire=None
                panel.sounded_at=-100
                panel.input_at=-100
                panel.input_chain=0
                panel.next_preview=0
                panel.keys=()
                panel.mouse.clear()
                panel.commands.clear()
                panel.lock=PositionLock()
                panel.movement=None
                panel.turns=steering.CameraTurns()
                panel.steering=steering.Steering()
                panel.gesture=harmony.Gesture()
                panel.halo=None
                panel.updated=-100
                demo.pause()
                refresh=read=next_log=0
            x,y,w=win.poll(active)
            if active:
                event=panel.inputs(now,tuple(k for k in KEYS if win.down(KEYS[k])),x,y,w,audio,volume)
                if gpu and (x or y) and panel.turns.gain:
                    refresh=0
                if event and not panel.issue:
                    audio.gesture(event,volume)
                previous=demo.parser
                try:
                    completed=demo.tick(win.demo_dir,now,read)
                except RuntimeError as error:
                    print('HUD demo task:',error,flush=True)
                    demo.pause()
                    completed=None
                    read=now+2
                if completed is not None:
                    if previous is not demo.parser:
                        panel.reset()
                    tracker=completed
                    prior=panel.wall_view
                    read=now+refresh_demo(panel,demo,win.demo_dir,now,tracker,audio,volume)
                    if gpu and panel.wall_view!=prior:
                        refresh=0
            if now>=refresh:
                try:
                    hint=f'Opacity {alpha:.0%}   Size {zoom:.0%}' if now<hint_until else ''
                    if now<fx_hint:
                        hint=f'F2 Sound {volume:.0%}   F3 Visuals {intensity:.0%}'
                    if active:
                        last_recap=tracker.summary(now) or last_recap
                    view=live_view(panel,tracker,now,gpu,summary=last_recap,volume=volume,intensity=intensity,alpha=alpha,zoom=zoom,opacity_hint=hint) if active else None
                    if active:
                        viewport=getattr(getattr(demo,'parser',None),'viewport',None)
                        view["sampled_at"]=now
                        messages.put_nowait((game_rect(bounds(win),viewport),corner,view))
                    else:
                        messages.put_nowait(False)
                    if stream and now>=next_log:
                        next_log=now+.02
                        row=dict(at=now,visible=active)
                        if active:
                            row.update(view,corner=corner)
                            row.pop('wall_view',None)
                            row.pop('prediction',None)
                            row['steer']={k:v for k,v in view['steer'].items() if k!='history'}
                            if view['source']=='DEMO + INPUT':
                                r=panel.latest
                                row.update(demo=demo.path.name,demo_ms=r.get('demo_ms'),
                                           grounded=r.get('grounded'),eligible_turns=r.get('eligible_turns',0),
                                           age_ms=round((now-panel.updated)*1000))
                        log.rows.put_nowait(row)
                except queue.Full:
                    pass
                refresh=now+((.008 if gpu else .02) if active else .15)
            time.sleep((.004 if gpu else .008) if active else .035)
    finally:
        audio.close()
        demo.close()
        if log:
            log.close()
        stop_display(messages,child)

if __name__=='__main__':
    run()
