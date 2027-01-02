"""Static GoldSrc world surfaces for the external DX11 code-rain pass."""
from array import array
from concurrent.futures import ThreadPoolExecutor
from math import radians, sin, cos, tan, isfinite
from pathlib import Path
import os
import re
from struct import unpack_from

def map_path(folder,name):
    if not re.fullmatch(r'[A-Za-z0-9_!+()-]{1,120}',name):
        return
    base=Path(folder)
    override=os.getenv('CS_MAP_ROOT')
    roots=([Path(override)] if override else [])+[base,base.with_name('cstrike_downloads'),base.with_name('valve')]
    for root in roots:
        path=root/'maps'/(name+'.bsp')
        if path.is_file():
            return path

def static_faces(entities,models,total):
    # Include opaque fixed brushwork (platforms, trim and steps). Dynamic
    # brushes have no reliable pose in the external renderer.
    seen=set()
    for block in re.findall(rb'[{]([^{}]*)[}]',bytes(entities)):
        props=dict(re.findall(rb'"([^"]*)"\s*"([^"]*)"',block))
        if props.get(b'classname') not in (b'func_wall',b'func_illusionary'):
            continue
        model=props.get(b'model',b'')
        if not re.fullmatch(rb'[*][1-9][0-9]{0,5}',model):
            continue
        idx=int(model[1:])
        if idx>=len(models)//64 or props.get(b'rendermode',b'0')!=b'0':
            continue
        if props.get(b'effects',b'0')==b'128':
            continue
        try:
            origin=tuple(map(float,props.get(b'origin',b'0 0 0').split()))
        except ValueError:
            continue
        if len(origin)!=3 or not all(isfinite(v) and abs(v)<100000 for v in origin):
            continue
        first,count=unpack_from('<II',models,64*idx+56)
        if first+count>total or (idx,origin) in seen:
            continue
        seen.add((idx,origin))
        for face in range(first,first+count):
            yield face,origin


def mesh(path,glow=False,with_hull=False):
    with path.open('rb') as f:
        data=f.read(64*1024*1024+1)
    if len(data)>64*1024*1024 or len(data)<124 or unpack_from('<i',data)[0]!=30:
        raise ValueError('Expected a GoldSrc BSP v30')
    def lump(i):
        start,size=unpack_from('<II',data,4+i*8)
        if start+size>len(data):
            raise ValueError('Invalid BSP lump')
        return memoryview(data)[start:start+size]
    planes,textures,verts,info,faces,edges,indices,models=map(lump,(1,2,3,6,7,12,13,14))
    first,count=unpack_from('<II',models,56)
    if not count or first+count>len(faces)//20:
        raise ValueError('Invalid world model')
    batch=array('f')
    borders={}
    from itertools import chain
    world=((i,(0,0,0)) for i in range(first,first+count))
    for face,origin in chain(world,static_faces(lump(0),models,len(faces)//20)):
        plane,side,start,n,tex=unpack_from('<HHIHH',faces,20*face)
        if n<3 or n>1024 or start+n>len(indices)//4:
            raise ValueError('Invalid face edges')
        nx,ny,nz=unpack_from('<3f',planes,20*plane)
        sign=-1 if side else 1
        # Transparent surfaces still write depth, masking rain on farther walls.
        wall=abs(nz)<.85
        texture=unpack_from('<I',info,40*tex+32)[0]
        offset=unpack_from('<I',textures,4+texture*4)[0]
        solid=True
        if offset!=0xffffffff:
            name=bytes(textures[offset:offset+16]).split(b'\0')[0].lower()
            solid=not name.startswith((b'sky',b'!',b'null',b'clip',b'trigger'))
        wall &= solid
        points=[]
        for j in range(start,start+n):
            edge=unpack_from('<i',indices,j*4)[0]
            vertex=unpack_from('<H',edges,4*abs(edge)+2*(edge<0))[0]
            point=unpack_from('<3f',verts,vertex*12)
            if not all(isfinite(x) and abs(x)<100000 for x in point):
                raise ValueError('Invalid BSP vertex')
            points.append(tuple(a+b for a,b in zip(point,origin)) if any(origin) else point)
        for j in range(1,n-1):
            if glow and solid:
                # Each bit identifies the edge opposite one triangle vertex.
                # Skip fan diagonals and only light shared, non-flat creases.
                for u,v,bit in ((j,j+1,2),(j+1,0,4),(0,j,8)):
                    if (v==0 and u!=n-1) or (u==0 and v!=1):
                        continue
                    a,b=points[u],points[v]
                    key=(a,b) if a<b else (b,a)
                    borders.setdefault(key,[]).append((len(batch)+11,bit,(nx,ny,nz)))
            batch.extend((*points[0],*points[j],*points[j+1],-ny*sign,nx*sign,float(wall)))
            if len(batch)>12*250000:
                raise ValueError('World mesh too large')
    for entries in borders.values():
        if len(entries)!=2:
            continue
        (i,mask,a),(j,other,b)=entries
        if abs(sum(x*y for x,y in zip(a,b)))<.995:
            batch[i]=int(batch[i])|mask
            batch[j]=int(batch[j])|other
    if with_hull:
        from camera_sync import Hull
        nodes=lump(9)
        return batch,Hull(planes,nodes,models) if nodes else None
    return batch

def camera_visibility(age):
    # Demo writes arrive in bursts. Hold through normal gaps and fade on loss.
    t=max(0.,min(1.,(age-.20)/.15))
    return 1.-t*t*(3.-2.*t)

def render_pose(source,now):
    # Advance only through a short handoff. Never accumulate estimates.
    _,view,at,*extra=source
    if not extra:
        return view,90.
    motion,fov=extra
    if motion and os.getenv('CS_CAMERA_PREDICT','1')!='0':
        dt=max(0.,min(.016,now-at))
        view=tuple(x+v*dt for x,v in zip(view,motion))
    return view,fov

def camera(view,w,h,now,levels,alpha,intensity,recorded_fov=90.):
    x,y,z,pitch,yaw,roll=view
    p,a,r=map(radians,(pitch,yaw,roll))
    cp,sp,ca,sa,cr,sr=cos(p),sin(p),cos(a),sin(a),cos(r),sin(r)
    try:
        fov=float(os.getenv('CS_WALL_FOV',recorded_fov))
    except ValueError:
        fov=90
    focal=1/tan(radians(fov if 5<=fov<=150 else 90)/2)
    # Treat recorded FOV as a 4:3 reference. Explicit overrides are
    # already horizontal angles for the actual viewport.
    if not os.getenv('CS_WALL_FOV'):
        focal*=min(1.,4*h/(3*w))
    return array('f',[x,y,z,now%4096,cp*ca,cp*sa,-sp,focal,
        cr*sa-sr*sp*ca,-cr*ca-sr*sp*sa,-sr*cp,focal*w/h,
        cr*sp*ca+sr*sa,cr*sp*sa-sr*ca,cr*cp,alpha*min(1,intensity),
        *(list(levels)+[0]*7)[:7],1/w])

class Loader:
    def __init__(self):
        self.hull=None
        self.pool=ThreadPoolExecutor(1)
        self.key=None
        self.future=None
        self.result=None

    def poll(self,key):
        if key!=self.key:
            self.hull=None
            self.key=key
            self.result=None
            if self.future:
                self.future.cancel()
            def load():
                path=map_path(*key)
                if path:
                    print('HUD map geometry',path,flush=True)
                return mesh(path,glow=os.getenv('CS_WALL_EDGES','1')!='0',with_hull=True) if path else (None,None)
            self.future=self.pool.submit(load)
        if self.future and self.future.done():
            try:
                self.result,self.hull=self.future.result()
            except Exception as error:
                print('Wall rain unavailable',error,flush=True)
            self.future=None
        return self.result
