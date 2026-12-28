"""Local, independent CS 1.6 HUD. F6 show/hide, F9 exit, F10 move."""
from collections import deque
import ctypes as C
from ctypes import wintypes as W
import multiprocessing as mp
import os
import queue
import time
from game_copilot import Windows, KEYS
from goldsrc import LiveDemo

GREEN='#60ebbe'
AMBER='#ffca70'
RED='#ff928a'
TEXT='#eff6ff'
MUTED='#a4b7c9'
BG='#101c2b'
CORNERS=('top-right','bottom-right','bottom-left','top-left')

def position(rect,w,h,corner):
    l,t,r,b=rect
    return (max(l,r-w-16) if corner.endswith('right') else l+16,
            max(t,b-h-16) if corner.startswith('bottom') else t+16)

class Dashboard:
    def __init__(self):
        self.best=0
        self.best_chain=0
        self.reset()

    def reset(self):
        self.turns=deque()
        self.mouse=deque()
        self.gains=deque(maxlen=8)
        self.latest=self.last_hop=self.last_model=None
        self.updated=self.landed=self.modeled=-100
        self.chain=0
        self.keys=()

    def inputs(self,t,keys,x,y,w):
        self.keys=keys
        if x and (('A' in keys)!=('D' in keys)):
            self.turns.append((t,('A' in keys)==(x<0)))
        self.mouse.append((t,x,y,w))
        for history,span in ((self.turns,2),(self.mouse,.12)):
            while history and history[0][0]<t-span:
                history.popleft()

    def report(self,t,r):
        if not r:
            return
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

    def view(self,t):
        live=t-self.updated<2
        hop=self.last_hop if live and t-self.landed<4 else None
        m=self.last_model if live and t-self.modeled<2 else None
        n=len(self.turns)
        ratio=sum(ok for _,ok in self.turns)/n if n>=12 else None
        x,y,w=(sum(row[i] for row in self.mouse) for i in [1,2,3])
        metrics=[]
        def add(label,val,color=TEXT):
            metrics.append((label,val,color))
        add('A/D match · 2s','—' if ratio is None else f'{ratio:.0%}',
            MUTED if ratio is None else GREEN if ratio>=.9 else AMBER)
        cue='Turn left with A, right with D.'
        if ratio is not None and ratio<.7:
            cue='Match your key to each turn.'
        elif ratio is not None:
            cue='Keep the turns smooth.'
        if not live:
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
        return dict(source='DEMO + INPUT' if live else 'INPUT ONLY',metrics=metrics,
                    keys=self.keys,mouse=(x,y,w),cue=cue,gains=list(self.gains) if live else [])

def dpi():
    u=C.WinDLL('user32')
    u.SetProcessDpiAwarenessContext(C.c_void_p(-4))
    return u

def draw(canvas,data,s):
    canvas.delete('all')
    def box(x,y,r,b,color):
        canvas.create_rectangle(x*s,y*s,r*s,b*s,fill=color,outline='')
    def label(x,y,value,color=TEXT,size=13,anchor='w'):
        canvas.create_text(x*s,y*s,text=value,fill=color,anchor=anchor,
                           font=('Segoe UI',-round(size*s),'bold'))
    box(0,0,4,368,GREEN)
    label(16,20,'GAME COPILOT',TEXT,14)
    label(288,20,data['source'],GREEN,11,'e')
    for i,k in enumerate('WASD'):
        left=16+34*i
        on=k in data['keys']
        box(left,42,left+29,70,GREEN if on else '#25374b')
        label(left+14,56,k,BG if on else TEXT,13,'center')
    x,y,w=data['mouse']
    direction=('←' if x<0 else '→' if x>0 else '·')+(' ↑' if y<0 else ' ↓' if y>0 else '')
    label(158,56,direction,TEXT,19)
    label(288,56,'Wheel ↑' if w>0 else 'Wheel ↓' if w<0 else 'Wheel ·',MUTED,12,'e')
    for i,(name,value,color) in enumerate(data['metrics']):
        label(16,93+i*26,name,MUTED)
        label(288,93+i*26,value,color,14,'e')
    if data['gains']:
        label(16,287,'Last hops',MUTED,12)
        peak=max(1,max(map(abs,data['gains'])))
        box(110,287,288,288,'#486177')
        for i,v in enumerate(reversed(data['gains'])):
            right=288-i*22
            box(right-15,287,right,287-16*v/peak,GREEN if v>=0 else RED)
    elif data['source']=='INPUT ONLY':
        label(16,157,'For speed and jump stats, record',MUTED,13)
        label(16,178,'a new gc_ demo in CS.',MUTED,13)
    box(12,310,292,342,'#1a3340')
    label(20,326,data['cue'],GREEN,14)
    label(16,355,'F6  Hide     F10  Move     F9  Exit',MUTED,11)

def render(messages):
    import tkinter as tk
    u=dpi()
    root=tk.Tk()
    root.withdraw()
    root.overrideredirect(True)
    root.attributes('-topmost',True)
    root.attributes('-alpha',max(.25,min(1,float(os.getenv('CS_HUD_ALPHA','.88')))))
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
    scale=max(.6,min(2,float(os.getenv('CS_HUD_SCALE','1'))))
    last=time.monotonic()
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
        l,t,r,b=rect
        s=min(scale,(r-l-32)/304,(b-t-32)/368)
        if s<.4:
            u.ShowWindow(hwnd,0)
            previous=None
            continue
        width,height=round(304*s),round(368*s)
        left,top=position(rect,width,height,corner)
        geometry=(left,top,width,height)
        if previous!=geometry:
            root.geometry(f'{width}x{height}')
            root.update_idletasks()
            u.SetWindowPos(hwnd,W.HWND(-1),left,top,width,height,0x50)
            previous=geometry
        draw(canvas,data,s)
    root.destroy()

def bounds(win):
    rect=W.RECT()
    point=W.POINT()
    hwnd=W.HWND(win.target)
    if not win.u.GetClientRect(hwnd,C.byref(rect)) or not win.u.ClientToScreen(hwnd,C.byref(point)):
        return (0,0,0,0)
    return point.x,point.y,point.x+rect.right,point.y+rect.bottom

def run():
    dpi()
    win=Windows(capture=False)
    demo=LiveDemo()
    panel=Dashboard()
    messages=mp.Queue(2)
    child=mp.Process(target=render,args=(messages,),daemon=True)
    child.start()
    enabled=True
    visible=False
    corner=os.getenv('CS_HUD_CORNER',CORNERS[0])
    if corner not in CORNERS:
        corner=CORNERS[0]
    held=set()
    refresh=read=0
    print('Overlay ready | F6 hide/show | F10 move | F9 exit | Focus CS',flush=True)
    try:
        while child.is_alive():
            now=time.monotonic()
            focused=win.focused()
            pressed={key for key in (117,120,121) if focused and win.down(key)}
            if 120 in pressed:
                return
            if 117 in pressed-held:
                enabled=not enabled
            if 121 in pressed-held:
                corner=CORNERS[(CORNERS.index(corner)+1)%4]
            held=pressed
            active=focused and enabled
            if active!=visible:
                visible=active
                panel.reset()
                demo.pause()
                refresh=read=0
            x,y,w=win.poll(active)
            if active:
                panel.inputs(now,tuple(k for k in KEYS if win.down(KEYS[k])),x,y,w)
                if now>=read:
                    panel.report(now,demo.poll(win.demo_dir))
                    read=now+.25
            if now>=refresh:
                try:
                    messages.put_nowait((bounds(win),corner,panel.view(now)) if active else False)
                except queue.Full:
                    pass
                refresh=now+(.05 if active else .15)
            time.sleep(.008 if active else .035)
        raise RuntimeError('Overlay display closed. Check Python tkinter and HUD settings.')
    finally:
        try:
            messages.put(None,timeout=.2)
        except queue.Full:
            pass
        child.join(.5)

if __name__=='__main__':
    run()
