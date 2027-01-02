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
    for root in (base,base.with_name('cstrike_downloads'),base.with_name('valve')):
        path=root/'maps'/(name+'.bsp')
        if path.is_file():
            return path

def mesh(path):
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
    for face in range(first,first+count):
        plane,side,start,n,tex=unpack_from('<HHIHH',faces,20*face)
        if n<3 or n>1024 or start+n>len(indices)//4:
            raise ValueError('Invalid face edges')
        nx,ny,nz=unpack_from('<3f',planes,20*plane)
        sign=-1 if side else 1
        # Transparent surfaces still write depth, masking rain on farther walls.
        wall=abs(nz)<.85
        texture=unpack_from('<I',info,40*tex+32)[0]
        offset=unpack_from('<I',textures,4+texture*4)[0]
        if offset!=0xffffffff:
            name=bytes(textures[offset:offset+16]).split(b'\0')[0].lower()
            wall &= not name.startswith((b'sky',b'!',b'null',b'clip',b'trigger'))
        points=[]
        for j in range(start,start+n):
            edge=unpack_from('<i',indices,j*4)[0]
            vertex=unpack_from('<H',edges,4*abs(edge)+2*(edge<0))[0]
            point=unpack_from('<3f',verts,vertex*12)
            if not all(isfinite(x) and abs(x)<100000 for x in point):
                raise ValueError('Invalid BSP vertex')
            points.append(point)
        for j in range(1,n-1):
            batch.extend((*points[0],*points[j],*points[j+1],-ny*sign,nx*sign,float(wall)))
            if len(batch)>12*250000:
                raise ValueError('World mesh too large')
    return batch

def camera(view,w,h,now,levels,alpha,intensity):
    x,y,z,pitch,yaw,roll=view
    p,a,r=map(radians,(pitch,yaw,roll))
    cp,sp,ca,sa,cr,sr=cos(p),sin(p),cos(a),sin(a),cos(r),sin(r)
    try:
        fov=float(os.getenv('CS_WALL_FOV','90'))
    except ValueError:
        fov=90
    focal=1/tan(radians(fov if 40<=fov<=150 else 90)/2)
    return array('f',[x,y,z,now%4096,cp*ca,cp*sa,-sp,focal,
        cr*sa-sr*sp*ca,-cr*ca-sr*sp*sa,-sr*cp,focal*w/h,
        cr*sp*ca+sr*sa,cr*sp*sa-sr*ca,cr*cp,alpha*min(1,intensity),
        *(list(levels)+[0]*7)[:7],1/w])

class Loader:
    def __init__(self):
        self.pool=ThreadPoolExecutor(1)
        self.key=None
        self.future=None
        self.result=None

    def poll(self,key):
        if key!=self.key:
            self.key=key
            self.result=None
            if self.future:
                self.future.cancel()
            def load():
                path=map_path(*key)
                return mesh(path) if path else None
            self.future=self.pool.submit(load)
        if self.future and self.future.done():
            try:
                self.result=self.future.result()
            except Exception as error:
                print('Wall rain unavailable',error,flush=True)
            self.future=None
        return self.result
