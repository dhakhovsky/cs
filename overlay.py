"""Local, independent CS 1.6 HUD. F6 show/hide, F9 exit, F10 move."""
from collections import deque
import ctypes as C
from ctypes import wintypes as W
import multiprocessing as mp
import os
import json
import sys
import queue
import hop_fx
import evolving
import steering
import harmony
import time
from game_copilot import Windows, KEYS
from goldsrc import LiveDemo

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
        self.best=0
        self.best_chain=0
        self.reset()

    def reset(self):
        self.effect=None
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

    def inputs(self,t,keys,x,y,w):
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
            add('Speed','Waiting for demo',MUTED)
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
        if retained:
            cue='Last demo readings · waiting for new data'
        if live and self.cap and t-self.cap[0]<1.2:
            hit=self.cap[1]
            cue=f"Possible speed cap  {hit['before']:.0f} → {hit['after']:.0f} UPS"
        effect=None
        if live and self.effect and 0<=t-self.effect[0]<hop_fx.DURATION:
            effect=self.effect
        return dict(halo=self.halo if self.halo and t-self.halo[0]<.36 else None,steer=self.steering.view(t),effect=effect,source='DEMO + INPUT' if live else 'LAST DEMO' if retained else 'INPUT ONLY',metrics=metrics,
                    keys=self.keys,mouse=(x,y,w),cue=cue,gains=list(self.gains) if self.latest else [])

def dpi():
    u=C.WinDLL('user32')
    u.SetProcessDpiAwarenessContext(C.c_void_p(-4))
    return u

def hud_scale(width,height,zoom):
    return min(zoom*max(1,height/900), (width-32)/640, (height-32)/320)

def opacity(value,taps):
    return max(.2,min(1,round(value+.1*((33 in taps)-(34 in taps)),2)))

def draw(canvas,data,s):
    canvas.delete('all')
    def label(x,y,value,color=TEXT,size=15):
        style=dict(text=value,font=('Segoe UI Black' if size>=17 else 'Segoe UI',-round(size*s),'bold'))
        canvas.create_text(x*s+1,y*s+1,fill='#030609',**style)
        canvas.create_text(x*s,y*s,fill=color,**style)
    metrics={name:(value,color) for name,value,color in data['metrics']}
    def stat(name,x,y,size=22):
        if name in metrics:
            value,color=metrics[name]
            label(x,y,name,TEXT,15)
            label(x,y+23,value,color,size)
    stat('Speed',320,10,25)
    stat('Air change',526,247)
    for x,names in [(114,['Air A/D · 2s','Input / ideal','Ground before']),
                    (526,['Chain / best','Session peak'])]:
        for i,name in enumerate(names):
            stat(name,x,88+i*53)
    stat('Last air A/D',114,247)
    label(526,194,data['source'],GREEN,13)
    if data['gains']:
        peak=max(1,max(map(abs,data['gains'])))
        for i,v in enumerate(reversed(data['gains'])):
            right=590-i*17
            canvas.create_rectangle((right-12)*s,220*s,right*s,(220-14*v/peak)*s,
                                    fill=GREEN if v>=0 else RED,outline='')
    elif data['source']=='INPUT ONLY':
        label(526,216,'Record a fresh gc_ demo',TEXT,12)
    if data.get('effect') and not data.get('opacity_hint'):
        at,delta=data['effect']
        hop_fx.paint(canvas,s,delta,time.monotonic()-at,data.get('intensity',1))
    if data.get('halo'):
        at,event=data['halo']
        harmony.halo(canvas,s,event,time.monotonic()-at,data.get('intensity',1))
    steering.paint(canvas,label,s,data['steer'],data['keys'])
    w=data['mouse'][2]
    label(400,107,'Wheel ↑' if w>0 else 'Wheel ↓' if w<0 else 'Wheel ·',TEXT,11)
    label(320,290,data['cue'],RED if data['cue'].startswith(('Lost speed','Possible speed cap')) else GREEN,15)
    if data.get('opacity_hint'):
        label(320,308,data['opacity_hint'],TEXT,13)

def render(messages):
    import tkinter as tk
    u=dpi()
    root=tk.Tk()
    root.withdraw()
    root.overrideredirect(True)
    root.attributes('-topmost',True)
    root.configure(bg=BG)
    root.attributes('-transparentcolor',BG)
    applied=None
    canvas=tk.Canvas(root,bg=BG,highlightthickness=0,bd=0)
    canvas.pack(fill='both',expand=True)
    root.geometry('1x1+0+0')
    root.deiconify()
    root.update_idletasks()
    u.GetParent.restype=W.HWND
    hwnd=W.HWND(u.GetParent(W.HWND(root.winfo_id())))
    # Layered + transparent routes clicks through. Never activate or appear in Alt-Tab.
    flags=0x80000|0x20|0x08000000|0x80
    u.SetWindowLongW(hwnd,-20,u.GetWindowLongW(hwnd,-20)|flags)
    if not hwnd or u.GetWindowLongW(hwnd,-20)&flags!=flags:
        root.destroy()
        raise RuntimeError('Unable to set click-through styles')
    u.ShowWindow(hwnd,0)

    last=time.monotonic()
    restore_at=0
    previous=None
    while mp.parent_process().is_alive():
        root.update()
        try:
            message=messages.get(timeout=.04)
        except queue.Empty:
            if time.monotonic()-last>1:
                u.ShowWindow(hwnd,0)
                previous=None
            continue
        last=time.monotonic()
        if message is None:
            break
        if not message:
            u.ShowWindow(hwnd,0)
            previous=None
            continue
        rect,corner,data=message
        if applied!=data['alpha']:
            applied=data['alpha']
            root.attributes('-alpha',applied)
        l,t,r,b=rect
        s=hud_scale(r-l,b-t,data['zoom'])
        if s<.4:
            u.ShowWindow(hwnd,0)
            previous=None
            continue
        width,height=round(640*s),round(320*s)
        left,top=position(rect,width,height,corner)
        recap=data.get('summary')
        if recap:
            # Reserve a strip below the HUD even at maximum zoom.
            s=min(s,(b-t-32)/392)
            width,height=round(640*s),round(320*s)
            x,y=position((l,t,r,b-round(72*s)),width,height,corner)
            left,top=l,y
            width,height=r-l,b-y
        geometry=(left,top,width,height)
        if previous!=geometry:
            root.geometry(f'{width}x{height}')
            root.update_idletasks()
        if previous!=geometry or last>=restore_at:
            restore_at=last+1
            u.SetWindowPos(hwnd,W.HWND(-1),left,top,width,height,0x50)
            previous=geometry
        draw(canvas,data,s)
        if recap:
            canvas.move('all',x-l,0)
            cx=width/2
            base=height-12
            canvas.create_rectangle(cx-320*s,base-66*s,cx+320*s,base,
                                    fill='#071520',outline=GREEN)
            for key,offset,size,color in [('stats',46,17,GREEN),('cue',20,16,TEXT)]:
                item=canvas.create_text(cx,base-offset*s,text=recap[key],fill=color,
                                        font=('Segoe UI Black' if size>=17 else 'Segoe UI',-round(size*s),'bold'))
                a,_,z,_=canvas.bbox(item)
                if z-a>620*s:
                    pixels=max(1,int(size*s*620*s/(z-a)))
                    canvas.itemconfigure(item,font=('Segoe UI',-pixels,'bold'))
    root.destroy()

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
        if audio and report:
            for _ in report.get('possible_penalties',[]):
                audio.cut(volume)
        if tracker and tracker.cues:
            if audio:
                for cue in tracker.cues:
                    audio.play(cue,volume)
            tracker.cues.clear()
        if tracker and tracker.events:
            panel.effect=(now,tracker.events[-1])
            tracker.events.clear()
        return .10
    except Exception as error:
        print('HUD demo error:',repr(error),flush=True)
        panel.reset()
        demo.pause()
        return 2

def run():
    dpi()
    win=Windows(capture=False)
    demo=LiveDemo()
    panel=Dashboard()
    messages=mp.Queue(2)
    child=mp.Process(target=render,args=(messages,),daemon=True)
    child.start()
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
    audio=evolving.Audio()
    tracker=evolving.Landings()
    volume=hop_fx.setting('CS_FX_VOLUME',.75)
    intensity=hop_fx.setting('CS_FX_VISUAL',1.)
    fx_hint=hint_until=0
    held=set()
    refresh=read=0
    print('Overlay ready | F2 sound | F3 effects | F6 hide/show | F10 move | PgUp/PgDn opacity | Home/End size | F9 exit | Focus CS',flush=True)
    try:
        while child.is_alive():
            now=time.monotonic()
            focused=win.focused()
            pressed={key for key in (33,34,35,36,113,114,117,120,121) if focused and win.down(key)}
            if 120 in pressed:
                return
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
                    audio.volume=volume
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
                panel.effect=None
                panel.keys=()
                panel.mouse.clear()
                panel.steering=steering.Steering()
                panel.gesture=harmony.Gesture()
                panel.halo=None
                panel.updated=-100
                demo.pause()
                refresh=read=0
            x,y,w=win.poll(active)
            if active:
                event=panel.inputs(now,tuple(k for k in KEYS if win.down(KEYS[k])),x,y,w)
                if event:
                    audio.gesture(event,volume)
                if now>=read:
                    read=now+refresh_demo(panel,demo,win.demo_dir,now,tracker,audio,volume)
            if now>=refresh:
                try:
                    hint=f'Opacity {alpha:.0%}   Size {zoom:.0%}' if now<hint_until else ''
                    if now<fx_hint:
                        hint=f'F2 Sound {volume:.0%}   F3 Visuals {intensity:.0%}'
                    view=dict(panel.view(now),summary=tracker.summary(now),volume=volume,intensity=intensity,alpha=alpha,zoom=zoom,opacity_hint=hint) if active else None
                    messages.put_nowait((bounds(win),corner,view) if active else False)
                    if stream:
                        row=dict(at=now,visible=active)
                        if active:
                            row.update(view,corner=corner)
                            row['steer']={k:v for k,v in view['steer'].items() if k!='history'}
                            if view['source']=='DEMO + INPUT':
                                r=panel.latest
                                row.update(demo=demo.path.name,demo_ms=r.get('demo_ms'),
                                           grounded=r.get('grounded'),eligible_turns=r.get('eligible_turns',0),
                                           age_ms=round((now-panel.updated)*1000))
                        print('HUD:'+json.dumps(row,separators=(',',':')),flush=True)
                except queue.Full:
                    pass
                refresh=now+(.02 if active else .15)
            time.sleep(.008 if active else .035)
        raise RuntimeError('Overlay display closed. Check Python tkinter and HUD settings.')
    finally:
        audio.close()
        try:
            messages.put(None,timeout=.2)
        except queue.Full:
            pass
        child.join(.5)

if __name__=='__main__':
    run()
