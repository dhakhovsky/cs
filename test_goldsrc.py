import io
import math
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import goldsrc as g
import game_copilot as companion

def header():
    return struct.pack('<8sii260s260sII',b'HLDEMO',5,48,b'flat',b'cstrike',0,0)

def frame(t,vx=250,ground=0,vz=10,buttons=0):
    ref=struct.pack('<17f5i13fi',*([0]*17),0,0,0,ground,0,vx,0,vz,*([0]*10),100)
    cmd=struct.pack('<hBx3f3fBxH',0,10,0,90,0,0,250,0,0,buttons)
    data=struct.pack('<f',t)+ref.ljust(232,b'\0')+cmd.ljust(52,b'\0')
    data+=struct.pack('<6f',800,100,320,500,10,10).ljust(132,b'\0')
    return struct.pack('<BfI',1,t,1)+data+bytes(44)+struct.pack('<I',3)+b'abc'

class Physics(unittest.TestCase):
    def test_projection_cap_and_side(self):
        a=g.air_step(250,0,0,0,250,10,320,10)
        self.assertAlmostEqual(a['vy'],-25)
        self.assertAlmostEqual(a['ideal_angle'],math.degrees(math.acos(5/250)))
        self.assertEqual(g.air_step(250,0,0,250,0,10,320,10)['gain'],0)
        self.assertLess(g.air_step(250,0,180,250,0,10,320,10)['gain'],0)
        self.assertAlmostEqual(g.air_step(250,0,0,0,-250,20,320,10)['vy'],30)
        self.assertAlmostEqual(g.air_step(250,0,0,0,250,10,100,10,.5)['vy'],-5)
        self.assertIsNone(g.air_step(0,0,0,0,250,10,320,10))

    def test_analytic_optimum_vs_sweep(self):
        for speed,wish,ms,aa in [(250,250,10,10),(300,320,10,100),(4,120,5,10),(100,15,5,10),(275,250,7,10)]:
            a=g.air_step(speed,0,0,wish,0,ms,320,aa)
            def gain(deg):
                x=math.cos(math.radians(deg))
                y=math.sin(math.radians(deg))
                push=max(0,min(aa*wish*ms/1000,min(30,wish)-speed*x))
                return math.hypot(speed+push*x,push*y)-speed
            self.assertAlmostEqual(gain(a['ideal_angle']),a['best_gain'])
            best=max(gain(i*.01) for i in range(18001))
            self.assertTrue(best-1e-8<=a['best_gain']<=best+.005)

    def test_partial_and_skipped_frames(self):
        data=header()+struct.pack('<BfI',3,0,1)+bytes(64)+frame(.1)
        parser=g.Demo()
        self.assertEqual(list(parser.read(io.BytesIO(data[:-1]))),[])
        s,=parser.read(io.BytesIO(data))
        self.assertEqual((s.vx,s.yaw,s.ms,s.side,s.maxspeed,s.airaccel),(250,90,10,250,320,10))
        self.assertFalse(s.ground)
        self.assertEqual(list(parser.read(io.BytesIO(data))),[])
        with self.assertRaises(ValueError):
            list(g.Demo().read(io.BytesIO(b'BAD'+bytes(541))))

    def test_jump_and_gap(self):
        a=g.Analyzer()
        for i in range(42):
            a.add(g.State(i*.01,i in (1,2,41),250+i,0,100,0,0,0,10,320,10,2 if i==3 else 0))
        r=a.report()
        self.assertEqual(r['hops'][0],dict(takeoff=253,landing=291,delta=38,air_ms=380,ground_delta=2,ground_before_ms=20))
        self.assertIn('291.0',companion.local({'physics':r}))
        self.assertIsNone(a.report())
        for i in (1,2,50):
            a.add(g.State(i*.01,i!=2,250,0,100,0,0,0,10,320,10,2))
        self.assertEqual(a.report()['hops'],[])

    def test_mismatch_suppresses_model(self):
        for dv in (-25,-5):
            a=g.Analyzer()
            for i in range(9):
                a.add(g.State(i*.01,False,250,dv*i,0,0,0,250,10,320,10,0))
            self.assertNotIn('model',a.report())
        a=g.Analyzer()
        for i in range(10):
            a.add(g.State(i*.01,False,250,0,0,0,250,0,10,320,10,0))
        r=a.report()
        self.assertEqual(r['matched'],9)
        self.assertIn('Widen',g.advice(r))

    def test_tail(self):
        with tempfile.TemporaryDirectory() as d:
            demo=g.LiveDemo()
            demo.since=0
            file=Path(d)/'gc_session.dem'
            file.write_bytes(header()+frame(.1))
            demo.pause()
            demo.resume+=1
            self.assertIsNone(demo.poll(d))
            with file.open('ab') as f:
                f.write(frame(.11,275))
            self.assertEqual(demo.poll(d)['last_speed'],275)
            self.assertIsNone(demo.poll(d))
            self.assertEqual(g.analyze(file)['frames'],2)

    def test_blank_writer_header_and_ground_loss(self):
        self.assertEqual(list(g.Demo().read(io.BytesIO(bytes(544)))),[])
        self.assertIn('landing',g.advice(dict(hops=[dict(ground_delta=-15)])))

class JumpCap(unittest.TestCase):
    def test_evidence(self):
        from dataclasses import replace
        p=g.State(.1,True,310,0,0,0,0,0,10,320,10,0)
        s=replace(p,t=.11,ground=False,vx=240,vz=260,buttons=2)
        with patch.dict(os.environ,CS_PLAYER_MAXSPEED='250'):
            a=g.Analyzer()
            a.add(p)
            a.add(s)
            r=a.report()
            self.assertEqual(r['possible_penalties'][0]['loss'],70)
            self.assertIn('Possible',g.advice(r))
            for other in (replace(s,vx=310),replace(s,vx=-240),replace(s,buttons=0),replace(s,t=.2)):
                self.assertIsNone(g.penalty_check(p,other))
            for other in (replace(p,ground=False),replace(p,vx=299),replace(p,vx=300)):
                self.assertIsNone(g.penalty_check(other,s))
        with patch.dict(os.environ,CS_PLAYER_MAXSPEED='0'):
            self.assertIsNone(g.penalty_check(p,s))

class AirMatch(unittest.TestCase):
    def test_ground_air_landing(self):
        a=g.Analyzer()
        def tick(i,ground,buttons=512,side=-250):
            a.add(g.State(i/100,ground,250,0,0,(i-24)%360,0,side,10,250,10,buttons))
        for i in range(20):
            tick(i,True)
        self.assertNotIn('air_samples',a.report())
        for i in range(20,32):
            tick(i,False)
        self.assertNotIn('air_match',a.report())
        tick(32,False,1024,250)
        tick(33,False,8,0)
        tick(34,False,1536,250)
        r=a.report()
        self.assertAlmostEqual(r['air_match'],11/12)
        self.assertEqual(r['air_samples'],1)
        tick(35,True)
        self.assertAlmostEqual(a.report()['air_match'],11/12)
        tick(36,False)
        self.assertAlmostEqual(a.report()['air_match'],11/12)
        tick(250,True)
        r=a.report()
        self.assertNotIn('air_match',r)
        self.assertAlmostEqual(r['last_air_match'],11/12)

class PovFlags(unittest.TestCase):
    def test_binary_ground_flag_and_sparse_air_commands(self):
        data=bytearray(header())
        for i in range(15):
            grounded=i in (0,14)
            row=bytearray(frame(.04*i,ground=int(grounded),vz=0 if grounded else 244-32*i,buttons=512))
            struct.pack_into('<f',row,9+244,i*2)
            struct.pack_into('<f',row,9+256,-250)
            data.extend(row)
        a=g.Analyzer()
        for s in g.Demo().read(io.BytesIO(data)):
            a.add(s)
        r=a.report()
        self.assertEqual((r['ground_frames'],r['air_frames']),(2,13))
        self.assertEqual((r['air_pairs'],r['air_samples']),(12,12))
        self.assertEqual(r['air_match'],1)
        self.assertEqual(r['tested'],0)
