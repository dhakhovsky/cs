"""Hardware D3D11 into a click-through Windows layered popup. No game handles."""
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
from functools import lru_cache
import time
import os
import queue
import uuid
import multiprocessing as mp
from gpu_scene import Scene, CELL, EM, GLYPHS

P=C.c_void_p
I=C.c_int32
U=C.c_uint32
F=C.c_float
ref=C.byref
def words(*args):
    return (U*len(args))(*args)

def check(hr):
    if hr<0:
        raise OSError(f'DirectX HRESULT 0x{hr&0xffffffff:08x}')

@lru_cache(None)
def prototype(result,types):
    return C.WINFUNCTYPE(result,P,*types)

def call(obj,index,result,*args):
    # COM ABI: all pointer arguments are explicitly pointer-sized.
    types=tuple(F if isinstance(a,F) else U if isinstance(a,int) else P for a in args)
    address=C.cast(obj,C.POINTER(C.POINTER(P)))[0][index]
    return prototype(result,types)(address)(obj,*args)

def create(obj,index,*args):
    result=P()
    check(call(obj,index,I,*args,ref(result)))
    if not result:
        raise RuntimeError('Missing DirectX object')
    return result

def release(obj):
    if obj:
        call(obj,2,U)

class Bitmap:
    def __init__(self,g,w,h):
        self.g=g
        self.dc=P(g.CreateCompatibleDC(None))
        self.bits=P()
        info=words(40,w,-h,0x200001,0,0,0,0,0,0,0)
        self.bmp=P(g.CreateDIBSection(self.dc,info,0,ref(self.bits),None,0))
        if not self.bmp or not self.dc:
            self.close()
            raise OSError('Cannot allocate HUD bitmap')
        self.old=P(g.SelectObject(self.dc,self.bmp))

    def close(self):
        if getattr(self,'old',None):
            self.g.SelectObject(self.dc,self.old)
        self.g.DeleteObject(self.bmp)
        self.g.DeleteDC(self.dc)

def font_atlas(g,device):
    side=CELL*16
    bmp=Bitmap(g,side,side)
    C.memset(bmp.bits,0,side*side*4)
    font=P(g.CreateFontW(-EM,0,0,0,700,0,0,0,1,0,0,4,0,'Segoe UI'))
    old=P(g.SelectObject(bmp.dc,font))
    try:
        widths=[]
        g.SetTextColor(bmp.dc,0xffffff)
        g.SetBkMode(bmp.dc,1)
        for i,ch in enumerate(GLYPHS):
            size=W.SIZE()
            if not g.GetTextExtentPoint32W(bmp.dc,ch,1,ref(size)):
                raise OSError('Font measurement failed')
            widths.append(size.cx)
            if not g.TextOutW(bmp.dc,i%16*CELL+(CELL-size.cx)//2,
                              i//16*CELL+(CELL-size.cy)//2,ch,1):
                raise OSError('Font rasterization failed')
        g.GdiFlush()
        class Data(C.Structure):
            _fields_=[('ptr',P),('pitch',U),('slice',U)]
        data=Data(bmp.bits,side*4,0)
        tex=create(device,5,words(side,side,1,1,87,1,0,1,8,0,0),ref(data))
        try:
            return create(device,7,tex,None),widths
        finally:
            release(tex)
    finally:
        g.SelectObject(bmp.dc,old)
        g.DeleteObject(font)
        bmp.close()

def shader(device,index,entry,profile,filename='hud.hlsl'):
    code=Path(__file__).with_name(filename).read_bytes()
    blob,err=P(),P()
    compile_shader=C.WinDLL('d3dcompiler_47').D3DCompile
    try:
        hr=compile_shader(code,C.c_size_t(len(code)),None,None,None,entry,profile,
                          0,0,ref(blob),ref(err))
        if hr<0 and err:
            raise ValueError(C.string_at(call(err,3,P)).decode(errors='replace'))
        check(hr)
        return create(device,index,P(call(blob,3,P)),P(call(blob,4,C.c_size_t)),None)
    finally:
        release(blob)
        release(err)

class Mapped(C.Structure):
    _fields_=[('data',P),('pitch',U),('depth',U)]

def iid(value):
    return ref((C.c_ubyte*16).from_buffer_copy(uuid.UUID(value).bytes_le))


class Composition:
    """One DirectComposition visual per popup, with a flip chain per size."""
    def __init__(self):
        self.refs=[]
        self.target=None

    def start(self,device,hwnd):
        def keep(obj):
            self.refs.append(obj)
            return obj
        dxgi=keep(create(device,0,iid('77db970f-6276-48ba-ba28-070143b4392c')))
        check(call(dxgi,12,I,1))  # IDXGIDevice1.SetMaximumFrameLatency
        adapter=keep(create(dxgi,7))
        self.factory=keep(create(adapter,6,iid('50c83a1c-e072-4c48-87b0-3630fa36a6d0')))
        self.lib=C.WinDLL('dcomp')
        self.comp=P()
        check(self.lib.DCompositionCreateDevice(dxgi,
            iid('c37ea93a-e7aa-450d-b16f-9746cb0407f3'),ref(self.comp)))
        keep(self.comp)
        self.target=keep(create(self.comp,6,hwnd,1))
        self.visual=keep(create(self.comp,7))
        check(call(self.target,3,I,self.visual))

    def attach(self,device,w,h,owned):
        # DXGI_SWAP_CHAIN_DESC1: premultiplied BGRA, flip sequential.
        desc=words(w,h,87,0,1,0,32,2,0,3,1,0)
        self.chain=create(self.factory,24,device,ref(desc),None)
        owned.append(self.chain)
        color=create(self.chain,9,0,iid('6f15aaf2-d208-4e89-9ab4-489535d34f9c'))
        owned.append(color)
        check(call(self.visual,15,I,self.chain))
        check(call(self.comp,3,I))
        return color

    def present(self):
        check(call(self.chain,8,I,0,0))

    def close(self):
        if self.target:
            call(self.target,3,I,None)
            call(self.comp,3,I)
            self.target=None
        while self.refs:
            release(self.refs.pop())


class Renderer:
    def __init__(self):
        self.objects=[]
        self.target=[]
        self.bitmap=None
        self.geometry=None
        self.hwnd=None
        self.composition=None
        self.device=P()
        self.ctx=P()
        self.wall_failed=os.getenv('CS_WALL_RAIN','1')=='0'
        self.wall_key=self.wall_depth=self.wall_loader=self.wall_program=None
        self.wall_buffers=[]
        self.wall_cache=None
        self.wall_stamp=None

    def start(self):
        u=self.u=C.WinDLL('user32')
        g=self.g=C.WinDLL('gdi32')
        for fn in (u.CreateWindowExW,g.CreateCompatibleDC,g.CreateDIBSection,
                   g.SelectObject,g.CreateFontW):
            fn.restype=P
        self.hwnd=P(u.CreateWindowExW(0x080800a0,'STATIC','Game Copilot DX11',
                                     0x80000000,0,0,1,1,None,None,None,None))
        if not self.hwnd:
            raise OSError('HUD popup unavailable')
        check(C.WinDLL('d3d11').D3D11CreateDevice(None,1,None,32,words(0xb000),1,
                                                7,ref(self.device),None,ref(self.ctx)))
        d,c=self.device,self.ctx
        def keep(obj):
            self.objects.append(obj)
            return obj
        vs=keep(shader(d,12,b'VSMain',b'vs_5_0'))
        ps=keep(shader(d,15,b'PSMain',b'ps_5_0'))
        srv,widths=font_atlas(g,d)
        keep(srv)
        self.scene=Scene(widths)
        self.buffer=keep(create(d,3,words(16+1024*48,2,4,0x10000,0,0),None))
        # Premultiplied ONE / INV_SRC_ALPHA for both color and alpha.
        blend=keep(create(d,20,words(0,0,*([1,2,6,1,2,6,1,15]*8))))
        self.vs,self.ps,self.blend=vs,ps,blend
        sampler=keep(create(d,23,words(0x15,3,3,3,0,1,1,0,0,0,0,0,0)))
        call(c,11,None,vs,None,0)
        call(c,9,None,ps,None,0)
        call(c,7,None,0,1,ref(self.buffer))
        call(c,8,None,0,1,ref(srv))
        call(c,10,None,0,1,ref(sampler))
        call(c,24,None,5)
        call(c,35,None,blend,None,0xffffffff)

    def fallback(self,error):
        print('HUD DX11 layered fallback:',error,flush=True)
        self.composition.close()
        self.composition=None
        self.discard()

    def enable_composition(self):
        if os.getenv('CS_PRESENT','').lower()=='layered':
            return
        self.discard()
        self.composition=Composition()
        try:
            self.composition.start(self.device,self.hwnd)
        except Exception as error:
            self.fallback(error)

    def discard(self):
        self.geometry=None
        self.wall_cache=None
        self.wall_stamp=None
        self.wall_depth=None
        if self.bitmap:
            self.bitmap.close()
            self.bitmap=None
        while self.target:
            release(self.target.pop())

    def resize(self,rect):
        l,t,r,b=rect
        w,h=r-l,b-t
        if self.geometry!=(w,h):
            self.discard()
            self.bitmap=Bitmap(self.g,w,h)
            if self.composition:
                try:
                    # Initialize the click-through base once. All visible pixels
                    # subsequently live in the compositor's GPU visual.
                    C.memset(self.bitmap.bits,0,w*h*4)
                    self.layer(rect,w,h)
                    self.color=self.composition.attach(self.device,w,h,self.target)
                    self.view=create(self.device,9,self.color,None)
                    self.target.append(self.view)
                    print('HUD DX11 DirectComposition',w,h,flush=True)
                except Exception as error:
                    self.fallback(error)
                    return self.resize(rect)
            else:
                self.color=create(self.device,5,words(w,h,1,1,87,1,0,0,32,0,0),None)
                self.target.append(self.color)
                self.view=create(self.device,9,self.color,None)
                self.target.append(self.view)
                self.staging=create(self.device,5,words(w,h,1,1,87,1,0,3,0,0x20000,0),None)
                self.target.append(self.staging)
            call(self.ctx,44,None,1,(F*6)(0,0,w,h,0,1))
            self.geometry=w,h
        return w,h

    def probe(self):
        # Draw before showing the window. Check for a transparent background,
        # a real glyph and correctly premultiplied half-alpha white.
        s=self.scene
        s.sprite(16,16,24,24,'#ffffff',.5,1)
        s.text(48,16,'H','#ffffff',22)
        self.present((0,0,64,32),dict(fire=[],intensity=0),0,show=False)
        pixels=C.string_at(self.bitmap.bits,64*32*4)
        index=(16*64+16)*4
        if (any(pixels[:4]) or not all(105<=v<=130 for v in pixels[index:index+4])
                or not any(max(pixels[(i*64+32)*4+3:(i+1)*256:4])>96 for i in range(32))):
            raise RuntimeError('GPU transparency or glyph check failed')
        s.items.clear()

    def wall_pass(self,w,h,data,now):
        source=data.get('wall_view')
        if not source or not data['intensity'] or self.wall_failed:
            return
        import wall_rain
        if not self.wall_loader:
            self.wall_loader=wall_rain.Loader()
        key,_,at=source[:3]
        view,fov=wall_rain.render_pose(source,now)
        visibility=wall_rain.camera_visibility(now-at)
        if not visibility:
            self.wall_status='STALE VIEW'
            return
        mesh=self.wall_loader.poll(key)
        if not mesh:
            self.wall_status='LOADING' if self.wall_loader.future else 'NO MAP'
            return
        d,c=self.device,self.ctx
        if not data.get('position_locked',True):
            self.wall_status='STAND STILL'
            return
        packet=data.get('prediction')
        hull=getattr(self.wall_loader,'hull',None)
        if packet and hull:
            from camera_sync import predict
            movement,history,lag=packet
            view=predict(source[1][:3]+view[3:],movement,history,at,now,lag,hull)
        stamp=(key,view,data['alpha'],data['intensity'],w,h,fov)
        if self.wall_stamp==stamp and now-self.wall_time<1/60:
            call(c,33,None,0,None,None)
            call(c,47,None,self.color,self.wall_cache)
            call(c,33,None,1,ref(self.view),None)
            return True
        if not self.wall_program:
            def keep(obj):
                self.objects.append(obj)
                return obj
            self.wall_program=(keep(shader(d,12,b'WallVS',b'vs_5_0','wall_rain.hlsl')),
                               keep(shader(d,15,b'WallPS',b'ps_5_0','wall_rain.hlsl')),
                               keep(create(d,3,words(96,2,4,0x10000,0,0),None)),
                               keep(create(d,22,words(3,1,0,0,0,0,1,0,0,0))))
        if not self.wall_cache:
            self.wall_cache=create(d,5,words(w,h,1,1,87,1,0,0,0,0,0),None)
            self.target.append(self.wall_cache)
        if not self.wall_depth:
            depth=create(d,5,words(w,h,1,1,40,1,0,0,64,0,0),None)
            self.target.append(depth)
            self.wall_depth=create(d,10,depth,None)
            self.target.append(self.wall_depth)
        if key!=self.wall_key:
            while self.wall_buffers:
                release(self.wall_buffers.pop()[0])
            self.wall_key=None
            class Data(C.Structure):
                _fields_=[('ptr',P),('pitch',U),('slice',U)]
            for start in range(0,len(mesh),12288):
                chunk=mesh[start:start+12288]
                count=len(chunk)//12
                chunk.extend([0.]*(12288-len(chunk)))
                init=Data(chunk.buffer_info()[0],0,0)
                buf=create(d,3,words(49152,1,4,0,0,0),ref(init))
                self.wall_buffers.append((buf,count))
            self.wall_key=key
        vs,ps,constants,raster=self.wall_program
        params=wall_rain.camera(view,w,h,now,data['rain_levels'],data['alpha']*visibility,data['intensity'],fov)
        mapped=Mapped()
        check(call(c,14,I,constants,0,4,0,ref(mapped)))
        try:
            C.memmove(mapped.data,params.buffer_info()[0],96)
        finally:
            call(c,15,None,constants,0)
        try:
            call(c,33,None,1,ref(self.view),self.wall_depth)
            call(c,53,None,self.wall_depth,1,F(1),0)
            call(c,43,None,raster)
            call(c,35,None,None,None,0xffffffff)
            call(c,11,None,vs,None,0)
            call(c,9,None,ps,None,0)
            call(c,7,None,1,1,ref(constants))
            call(c,16,None,1,1,ref(constants))
            for buf,count in self.wall_buffers:
                call(c,7,None,0,1,ref(buf))
                call(c,21,None,3,count,0,0)
        finally:
            call(c,33,None,1,ref(self.view),None)
            call(c,43,None,None)
            call(c,35,None,self.blend,None,0xffffffff)
            call(c,11,None,self.vs,None,0)
            call(c,9,None,self.ps,None,0)
            call(c,7,None,0,1,ref(self.buffer))
        call(c,33,None,0,None,None)
        call(c,47,None,self.wall_cache,self.color)
        call(c,33,None,1,ref(self.view),None)
        self.wall_stamp,self.wall_time=stamp,now
        return True

    def present(self,rect,data,now,show=True,layout=None,draw=None,corner=None,elapsed=0):
        w,h=self.resize(rect)
        c=self.ctx
        call(c,33,None,1,ref(self.view),None)
        call(c,50,None,self.view,(F*4)())
        m=Mapped()
        if show:
            self.wall_status=('FX OFF' if not data['intensity'] else
                              'OFF' if self.wall_failed else 'NO VIEW')
            try:
                walls=self.wall_pass(w,h,data,now)
            except Exception as error:
                print('Wall rain disabled',error,flush=True)
                self.wall_failed=True
                self.wall_status="ERROR"
                walls=False
            calibrate=walls and not data.get('turn_calibrated') and os.getenv('CS_CAMERA_PREDICT','1')!='0'
            status=('WALL' if calibrate else 'WALL LOCKED') if walls else self.wall_status
            if status!=getattr(self,'last_status',None):
                print('HUD DX11 rain',status,flush=True)
                self.last_status=status
            display=dict(data,renderer='DX11 '+status)
            if status=='STAND STILL':
                display['opacity_hint']=f"CALIBRATION 1/2   Stand still   {data.get('lock_progress',0)}%"
            elif calibrate:
                display['opacity_hint']='CALIBRATION 2/2   Turn left and right'
            if walls or status in ('STALE VIEW','STAND STILL'):
                display.update(rain=0,rain_levels=())
            self.scene.frame(rect,corner,display,now,elapsed,layout,draw)
        for buf,count in self.scene.batches(w,h,data['fire'],now,data['intensity']):
            check(call(c,14,I,self.buffer,0,4,0,ref(m)))
            try:
                C.memmove(m.data,buf.buffer_info()[0],len(buf)*4)
            finally:
                call(c,15,None,self.buffer,0)
            call(c,21,None,4,count,0,0)
        call(c,33,None,0,None,None)
        if self.composition:
            try:
                self.composition.present()
            except OSError as error:
                self.fallback(error)  # next snapshot redraws via layered DX11
            return
        call(c,47,None,self.staging,self.color)
        check(call(c,14,I,self.staging,0,1,0,ref(m)))
        try:
            dst=self.bitmap.bits.value
            if m.pitch==w*4:
                C.memmove(dst,m.data,h*m.pitch)
            else:
                for row in range(h):
                    C.memmove(dst+row*w*4,m.data+row*m.pitch,w*4)
        finally:
            call(c,15,None,self.staging,0)
        if not show:
            return
        self.layer(rect,w,h)

    def layer(self,rect,w,h):
        blend=(C.c_ubyte*4)(0,0,255,1)
        if not self.u.UpdateLayeredWindow(self.hwnd,None,ref(W.POINT(*rect[:2])),
                    ref(W.SIZE(w,h)),self.bitmap.dc,ref(W.POINT()),0,ref(blend),2):
            raise OSError('Layered window presentation failed')

    def close(self):
        if self.composition:
            self.composition.close()
        if self.hwnd:
            self.u.DestroyWindow(self.hwnd)
        self.discard()
        if self.wall_loader:
            self.wall_loader.pool.shutdown(wait=False,cancel_futures=True)
        while self.wall_buffers:
            release(self.wall_buffers.pop()[0])
        for obj in reversed(self.objects):
            release(obj)
        release(self.ctx)
        release(self.device)

def render(messages,layout,draw,heartbeat):
    gpu=Renderer()
    try:
        gpu.start()
        gpu.probe()
        gpu.enable_composition()
        fps=max(30,min(144,int(os.getenv('CS_GPU_FPS','120'))))
        print(f'HUD Direct3D 11 hardware ready, target {fps} FPS',flush=True)
        visible=False
        message=False
        msg=W.MSG()
        received=deadline=restore=0
        frames=0
        ages=[]
        camera_ages=[]
        costs=[]
        started=time.monotonic()
        while mp.parent_process().is_alive():
            while gpu.u.PeekMessageW(ref(msg),None,0,0,1):
                gpu.u.TranslateMessage(ref(msg))
                gpu.u.DispatchMessageW(ref(msg))
            try:
                message=messages.get_nowait() if visible else messages.get(timeout=.035)
                received=time.monotonic()
                while message is not None:
                    message=messages.get_nowait()
            except queue.Empty:
                pass
            if message is None:
                break
            now=time.monotonic()
            if not message or now-received>.5:
                if visible:
                    gpu.u.ShowWindow(gpu.hwnd,0)
                    gpu.scene.angle=None
                    ages.clear()
                    camera_ages.clear()
                    costs.clear()
                visible=False
                continue
            rect,corner,data=message
            l,t,r,b=rect
            if r-l<320 or b-t<240:
                gpu.u.ShowWindow(gpu.hwnd,0)
                visible=False
                continue
            sampled=data.get('sampled_at',received)
            gpu.present(rect,data,now,True,layout,draw,corner,max(0,now-sampled))
            submitted=time.monotonic()
            ages.append(max(0,now-sampled)*1000)
            if data.get('wall_view'):
                camera_ages.append(max(0,submitted-data['wall_view'][2])*1000)
            costs.append((submitted-now)*1000)
            if not visible or now>=restore:
                if not gpu.u.SetWindowPos(gpu.hwnd,P(-1),l,t,r-l,b-t,0x50):
                    raise OSError('Cannot place DX11 overlay above CS')
                if not gpu.u.IsWindowVisible(gpu.hwnd):
                    raise OSError('DX11 overlay stayed hidden')
                restore=now+1
            heartbeat.value=now
            if not visible:
                visible=True
                started=now
                frames=0
            frames+=1
            if now-started>=10:
                p95=lambda values: sorted(values)[int(.95*(len(values)-1))]
                camera_info=(f' | p95 camera read to submit {p95(camera_ages):.1f} ms'
                             if camera_ages else '')
                camera_ages.clear()
                print(f'HUD DX11 overlay {frames/(now-started):.1f} FPS | '
                      f'p95 input age {p95(ages):.1f} ms | render {p95(costs):.1f} ms{camera_info}',flush=True)
                ages.clear()
                costs.clear()
                frames=0
                started=now
            deadline=max(now,deadline)+1/fps
            time.sleep(max(0,deadline-time.monotonic()))
    finally:
        gpu.close()
