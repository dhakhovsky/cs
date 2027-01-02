import io
import tempfile
import unittest
from pathlib import Path
from struct import pack,pack_into
from unittest.mock import patch
import goldsrc
import wall_rain as wr
from test_goldsrc import header,frame

def world():
    lumps=[b'']*15
    lumps[1]=pack('<4fi4fi',-1,0,0,-64,0,0,0,1,0,2)
    lumps[2]=pack('<II16s',1,8,b'brick')
    lumps[3]=b''.join(pack('<3f',*p) for p in [(64,0,0),(64,64,0),(64,64,64),(64,0,64),(0,0,0)])
    lumps[6]=bytes(40)
    lumps[7]=pack('<HHIHH8xHHIHH8x',0,0,0,4,0,1,0,4,3,0)
    lumps[12]=pack('<12H',0,1,2,1,2,3,3,0,1,4,4,0)
    lumps[13]=pack('<7i',0,-1,2,3,0,4,5)
    lumps[14]=pack('<56xII',0,2)
    buf=bytearray(pack('<I120x',30))
    for i,lump in enumerate(lumps):
        pack_into('<II',buf,4+8*i,len(buf),len(lump))
        buf.extend(lump)
    return buf

class WallRain(unittest.TestCase):
    def test_world_and_floor(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d,'cstrike_downloads','maps','flat.bsp')
            target.parent.mkdir(parents=True)
            target.write_bytes(world())
            base=Path(d,'cstrike')
            self.assertEqual(wr.map_path(base,'flat'),target)
            self.assertIsNone(wr.map_path(base,'../flat'))
            buf=wr.mesh(target)
            self.assertEqual(len(buf),36)
            self.assertEqual(list(buf[11::12]),[1,1,0])
            self.assertEqual(list(buf[6:9]),[64,64,64])
            self.assertEqual(list(buf[9:11]),[0,-1])
            target.write_bytes(world().replace(b'brick',b'sky00'))
            self.assertFalse(any(wr.mesh(target)[11::12]))
            target.write_bytes(world()[:-1])
            with self.assertRaises(ValueError):
                wr.mesh(target)

    def test_view_from_ref_params_and_reset(self):
        demo=goldsrc.Demo()
        packet=bytearray(frame(.1))
        pose=(15,20,32,10,90,0)
        pack_into('<6f',packet,13,*pose)
        list(demo.read(io.BytesIO(header()+packet)))
        self.assertEqual(demo.camera,pose)
        self.assertEqual(demo.map_name,'flat')
        list(demo.read(io.BytesIO(header()+packet+pack('<BfI',5,.2,2))))
        self.assertIsNone(demo.camera)

    def test_projection_and_levels(self):
        with patch.dict('os.environ',CS_WALL_FOV='90'):
            data=wr.camera((0,0,10,0,90,0),1920,1080,22,[1,.5],.6,1)
        self.assertEqual(len(data),24)
        self.assertAlmostEqual(data[5],1)
        self.assertAlmostEqual(data[8],1)
        self.assertAlmostEqual(data[11],16/9,places=5)
        self.assertAlmostEqual(data[14],1)
        self.assertEqual(list(data[16:23]),[1,.5,0,0,0,0,0])

    def test_live_only(self):
        from overlay import Dashboard,live_view
        from evolving import Landings
        panel=Dashboard()
        tracker=Landings()
        panel.wall_view=(('cstrike','flat'),(0,)*6,1)
        panel.report(1,dict(last_speed=251,peak_speed=260,hops=[]))
        panel.wall_disabled=False
        self.assertEqual(live_view(panel,tracker,1.1,True)["rain"],3)
        muted=live_view(panel,tracker,1.1,True,intensity=0)
        self.assertEqual(muted["rain"],0)
        self.assertIsNone(muted["wall_view"])
        self.assertIsNotNone(live_view(panel,tracker,1.1,True)['wall_view'])
        self.assertIsNone(live_view(panel,tracker,1.1,False)['wall_view'])
        self.assertIsNone(live_view(panel,tracker,1.4,True)['wall_view'])

    @unittest.skipUnless(__import__('os').name=='nt','Requires Windows DX11')
    def test_windows_wall_pass(self):
        from dx11 import Renderer
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder,'flat.bsp')
            path.write_bytes(world())
            buf=wr.mesh(path)
        gpu=Renderer()
        try:
            gpu.start()
            gpu.resize((0,0,640,480))
            gpu.wall_failed=False
            gpu.wall_loader=SimpleNamespace(poll=lambda key:buf,pool=SimpleNamespace(shutdown=lambda **kw:None))
            data=dict(wall_view=(('cstrike','flat'),(0,32,32,0,0,0),1),rain=9,
                      rain_levels=(1,)*7,alpha=.6,intensity=1)
            self.assertTrue(gpu.wall_pass(640,480,data,1.1))
            self.assertFalse(gpu.wall_pass(640,480,data,1.5))
        finally:
            gpu.close()

    def test_reuse_only_when_camera_unchanged(self):
        from dx11 import Renderer
        from types import SimpleNamespace
        gpu=Renderer()
        gpu.wall_failed=False
        gpu.wall_loader=SimpleNamespace(poll=lambda key:[1])
        key=('cstrike','flat')
        view=(0,32,32,0,0,0)
        gpu.wall_stamp=(key,view,.6,1,640,480,90.)
        gpu.wall_time=1
        gpu.view=gpu.color=gpu.wall_cache=gpu.ctx
        data=dict(wall_view=(key,view,1),alpha=.6,intensity=1)
        with patch('dx11.call') as call:
            self.assertTrue(gpu.wall_pass(640,480,data,1.01))
            self.assertEqual([c.args[1] for c in call.call_args_list],[33,47,33])
            data['wall_view']=(key,(0,32,32,0,90,0),1)
            with patch('dx11.shader',side_effect=RuntimeError('redraw')):
                with self.assertRaisesRegex(RuntimeError,'redraw'):
                    gpu.wall_pass(640,480,data,1.02)

    def test_default_dx11_with_tk_override(self):
        from overlay import prefer_gpu
        with patch.dict('os.environ',{},clear=True):
            self.assertTrue(prefer_gpu())
        with patch.dict('os.environ',CS_RENDERER='TK'):
            self.assertFalse(prefer_gpu())

    def test_pillarbox_viewport(self):
        from overlay import game_rect
        demo=goldsrc.Demo()
        packet=bytearray(frame(.2))
        pack_into('<4i',packet,9+212,0,0,1440,900)
        h=bytearray(header())
        pack_into('<260s',h,16,b'maps/de_test.bsp')
        list(demo.read(io.BytesIO(h+packet)))
        self.assertEqual(demo.map_name,'de_test')
        rect=(-5120,0,0,1440)
        self.assertEqual(game_rect(rect,demo.viewport),(-3712,0,-1408,1440))
        self.assertEqual(game_rect(rect,(1435,0,2250,1440)),(-3685,0,-1435,1440))
        self.assertEqual(game_rect(rect,(0,0,0,0)),rect)
        self.assertEqual(game_rect(rect,(0,0,5120,1440)),rect)

    def test_sloped_wall(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder,'slope.bsp')
            data=world()
            pack_into('<3f',data,124,-.8,0,.6)
            from struct import unpack_from
            verts=unpack_from('<I',data,4+3*8)[0]
            for idx in (2,3):
                pack_into('<f',data,verts+12*idx,112)
            path.write_bytes(data)
            self.assertEqual(list(wr.mesh(path)[11::12]),[1,1,0])

    def test_static_ledge_occludes_rain(self):
        from struct import unpack_from
        data=world()
        models=unpack_from('<I',data,4+14*8)[0]
        pack_into('<I',data,models+60,1)
        data.extend(pack('<56xII',1,1))
        pack_into('<I',data,8+14*8,128)
        entity=b'{"classname" "func_wall" "model" "*1" "origin" "0 0 12"}'
        pack_into('<II',data,4,len(data),len(entity))
        data.extend(entity)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d,'step.bsp')
            path.write_bytes(data)
            mesh=wr.mesh(path)
            self.assertEqual(list(mesh[11::12]),[1,1,0])
            self.assertEqual(mesh[26],12)
            path.write_bytes(data.replace(b'func_wall',b'func_door'))
            self.assertEqual(len(wr.mesh(path)),24)

    def test_only_shared_crease_lights_up(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder,'corner.bsp')
            data=world()
            path.write_bytes(data)
            # Same 0-1 edge on wall and floor, no diagonal across the quad.
            self.assertEqual(list(wr.mesh(path,glow=True)[11::12]),[9,1,8])
            pack_into('<3f',data,144,-1,0,0)
            path.write_bytes(data)
            self.assertEqual(list(wr.mesh(path,glow=True)[11::12]),[1,1,1])

    def test_render_pose_and_zoom(self):
        demo=goldsrc.Demo()
        packets=bytearray(header())
        for t,x,yaw in ((.01,10,359),(.02,12,1)):
            packet=bytearray(frame(t))
            pack_into('<6f',packet,13,x,20,32,0,yaw,0)
            packets.extend(packet)
        packets.extend(pack('<BfI28xf',4,.02,2,45))
        list(demo.read(io.BytesIO(packets)))
        at=demo.camera_at
        source=(None,demo.camera,at,demo.motion,demo.fov)
        with patch.dict('os.environ',{},clear=True):
            pose,fov=wr.render_pose(source,at+.005)
            self.assertAlmostEqual(pose[0],13,places=4)
            self.assertAlmostEqual(pose[4],2,places=4)
            self.assertEqual(fov,45)
            self.assertAlmostEqual(wr.camera(pose,800,600,1,[],1,1,fov)[7],2.414214,places=5)
            self.assertLess(wr.render_pose(source,at+.5)[0][0],16)
        list(demo.read(io.BytesIO(packets)))
        self.assertEqual(demo.camera_at,at)

    def test_stale_pose_blocks_projection(self):
        from dx11 import Renderer
        gpu=Renderer()
        gpu.wall_failed=False
        gpu.wall_loader=object()
        data=dict(wall_view=(('cstrike','flat'),(0,)*6,1,None,90),intensity=1)
        self.assertFalse(gpu.wall_pass(800,600,data,1.36))
        self.assertEqual(gpu.wall_status,'STALE VIEW')

    def test_camera_bursts_and_widescreen(self):
        for age in (.039,.041,.08,.15,.2):
            self.assertEqual(wr.camera_visibility(age),1)
        self.assertAlmostEqual(wr.camera_visibility(.275),.5)
        self.assertEqual(wr.camera_visibility(.36),0)
        with patch.dict('os.environ',{},clear=True):
            for w,h in ((1024,768),(1440,900),(1920,1080)):
                data=wr.camera((0,)*6,w,h,1,[],1,1)
                self.assertAlmostEqual(data[7]*w/2,h*2/3,places=4)
                self.assertAlmostEqual(data[11],4/3,places=5)

    def test_camera_learns_delayed_turns(self):
        from steering import CameraTurns
        turns=CameraTurns()
        counts=[((i*37+i*i*13)%43)-21 for i in range(250)]
        for i,x in enumerate(counts):
            turns.add(i*.008,x,0)
            if i%10==0:
                yaw=(-.05*sum(counts[:max(0,i-5)]))%360
                source=('map',(0,0,0,0,yaw,0),i*.008,(1,2,3,4,5,6),90)
                turns.observe(source)
        self.assertAlmostEqual(turns.gain,.05,delta=.01)
        self.assertAlmostEqual(turns.lag,.048,delta=.009)
        changed=turns.adjust(source,1.992)
        self.assertEqual(changed[3],(1,2,3,0,0,0))
        self.assertEqual(turns.adjust(source,3),source)
