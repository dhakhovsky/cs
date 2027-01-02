import unittest
import io
from struct import pack,pack_into
from dataclasses import replace
from camera_sync import Hull,predict
from goldsrc import State,Demo
from test_goldsrc import frame,header

def hull():
    # Solid below z=0 and beyond x=10. Duck hull can pass under the wall.
    planes=pack('<4fi4fi',0,0,1,0,2,1,0,0,10,0)
    nodes=pack('<IhhIhhIhh',0,1,-2,1,-2,-1,0,-1,-2)
    return Hull(planes,nodes,pack('<40x3i12x',0,0,2))

class Sync(unittest.TestCase):
    def setUp(self):
        self.state=State(1,False,200,0,0,0,0,0,10,250,10,0,(0,0,10))
        self.eye=(0,0,38,0,0,0)

    def test_gravity_strafe_and_rebase(self):
        data=(self.state,800,100,10,4)
        view=predict(self.eye,data,[],1,1.01,.03,hull())
        self.assertAlmostEqual(view[0],8)
        self.assertAlmostEqual(view[2],38-.64)
        self.assertLess(predict(self.eye,data,[(1,0,1,0)],1,1.04,0,hull())[1],0)
        shifted=(1,0,38,0,0,0)
        self.assertEqual(predict(shifted,data,[],1.04,1.04,0,hull()),shifted)
        self.assertEqual(predict(self.eye,data,[],1,2,0,hull()),self.eye)

    def test_slide_and_duck(self):
        p,v,_=hull().move((9,0,10),(200,100,0),.01,False)
        self.assertLess(p[0],10)
        self.assertAlmostEqual(p[1],1)
        self.assertEqual(v,(0,100,0))
        self.assertEqual(hull().move((9,0,10),(200,100,0),.01,True)[0][0],11)

    def test_landing(self):
        p,v,ground=hull().move((1,0,1),(0,0,-250),.01,False)
        self.assertTrue(ground)
        self.assertGreaterEqual(p[2],0)
        self.assertEqual(v[2],0)

    def test_braking_and_limit(self):
        data=(replace(self.state,ground=True,vx=100),800,100,10,4)
        v=predict(self.eye,data,[(1,0,0,0)],1,1.1,.04,hull())
        self.assertLess(v[0],8)
        self.assertGreater(v[0],5)

    def test_reset_on_teleport(self):
        demo=Demo()
        buf=bytearray(header())
        for i,x in enumerate((1,3,300)):
            data=bytearray(frame(.01*(i+1)))
            pack_into('<3f',data,13,x,0,38)
            pack_into('<3f',data,113,x,0,10)
            buf.extend(data)
            list(demo.read(io.BytesIO(buf)))
            if i==1:
                self.assertEqual(demo.movement[1:],(800,100,10,0))
        self.assertIsNone(demo.movement)

    def test_corrupt_cycle_stops(self):
        h=hull()
        h.nodes=pack('<Ihh',0,0,0)
        self.assertEqual(h.trace((0,0,3),(0,0,4),False),(0.,None))

    def test_lock_requires_new_samples_then_tracks_movement(self):
        from camera_sync import PositionLock
        lock=PositionLock()
        for t in (0,.08,.12):
            self.assertFalse(lock.update('a',t,t,self.eye))
        self.assertFalse(lock.update('a',.12,1,self.eye))
        self.assertTrue(lock.update('a',.23,.23,self.eye))
        self.assertTrue(lock.update('a',.25,.25,(6,0,38,0,80,0)))
        self.assertFalse(lock.update('a',.26,.26,(300,0,38,0,80,0)))
        self.assertFalse(lock.update('b',.5,.5,self.eye))

    def test_no_lock_while_running_or_replaying_backlog(self):
        from camera_sync import PositionLock
        lock=PositionLock()
        for i in range(20):
            self.assertFalse(lock.update('a',i*.02,i*.02,(i,0,0,0,0,0)))
        for i in range(10):
            self.assertFalse(lock.update('b',1+i*.001,1+i*.05,self.eye))

    def test_calibration_progress_resets_on_motion(self):
        from camera_sync import PositionLock
        lock=PositionLock()
        self.assertEqual(lock.progress(),0)
        lock.update('map',0,0,self.eye)
        lock.update('map',.1,.1,self.eye)
        self.assertEqual(lock.progress(),50)
        lock.update('map',.2,.2,(6,0,38,0,0,0))
        self.assertEqual(lock.progress(),0)
        lock.update('map',.3,.3,(6,0,38,0,0,0))
        lock.update('map',.45,.45,(6,0,38,0,0,0))
        self.assertEqual(lock.progress(),100)

    def test_one_direction_is_not_enough(self):
        from steering import CameraTurns
        turns=CameraTurns()
        for i in range(20):
            turns.add(i*.07,30,0)
            turns.observe(('map',(0,0,28,0,-i*1.5,0),i*.07,None,90))
        self.assertEqual(turns.gain,0)
