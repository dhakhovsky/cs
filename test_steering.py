import unittest
import math
from steering import pointer_tip
from steering import Steering,paint,project,LIFT
from unittest.mock import Mock

class LiveMovement(unittest.TestCase):
    def test_angles_and_pairing(self):
        for keys,x,y,deg,state in [('A',-10,-10,135,'MATCH'),('D',10,10,-45,'MATCH'),
            ('A',10,0,0,'OPPOSITE'),('D',-10,0,180,'OPPOSITE'),('',10,0,0,'NO KEY'),
            ('AD',5,0,0,'BOTH KEYS'),('A',0,5,-90,'NO TURN'),('',0,0,None,'IDLE')]:
            a=Steering()
            a.add(0,keys,x,y)
            r=a.view(0)
            self.assertEqual((r['angle'],r['state']),(deg,state))
            canvas=Mock()
            paint(canvas,Mock(),1,r,keys)
            for line in canvas.create_line.call_args_list:
                for x,y in zip(line.args[::2],line.args[1::2]):
                    self.assertFalse(abs(x-320)<100 and abs(y-160)<30)

    def test_order(self):
        for key_t,mouse_t in [(.08,.12),(.12,.08),(.08,.08)]:
            a=Steering()
            for i in range(20):
                t=i*.01
                a.add(t,'A' if t<key_t else 'D',-10 if t<mouse_t else 10,0)
            r=a.view(t)
            self.assertEqual(r['mouse_after_key_ms'],round((mouse_t-key_t)*1000))
            self.assertEqual(r['state'],'MATCH')
            self.assertEqual(any(k!=m for slot,k,m in r['history']),key_t!=mouse_t)
            a.add(2,(),0,0)
            self.assertIsNone(a.view(2)['mouse_after_key_ms'])
            self.assertEqual(a.view(2)['state'],'IDLE')

    def test_pause_is_not_lag(self):
        a=Steering()
        a.add(0,'A',-10,0)
        a.add(1,'D',10,0)
        self.assertIsNone(a.view(1)['mouse_after_key_ms'])

    def test_needle_tracks_live_speed(self):
        from overlay import Dashboard
        panel=Dashboard()
        panel.inputs(0,['D'],10,0,0)
        for speed,length in [(100,39),(200,78),(250,97.5),(300,117),(350,136.5),(500,195)]:
            panel.report(0,dict(last_speed=speed,peak_speed=speed,hops=[]))
            steer=panel.view(0)['steer']
            self.assertAlmostEqual(steer['needle'],length)
            canvas=Mock()
            paint(canvas,Mock(),1,steer,['D'])
            self.assertIn(pointer_tip(0,length),[c.args[-2:] for c in canvas.create_polygon.call_args_list])
        self.assertEqual(panel.view(3)['steer']['needle'],26)

    def test_idle_hides_only_the_readout(self):
        label=Mock()
        paint(Mock(),label,1,Steering().view(0),[])
        self.assertEqual([c.args[2] for c in label.call_args_list if c.args[1]>=202],['KEY','MOUSE'])

    def test_raised_pointer_and_perspective(self):
        from steering import DIAL_Y
        self.assertLess(project(0,0,LIFT)[1],DIAL_Y)
        self.assertGreater(project(-90,39)[1]-DIAL_Y,DIAL_Y-project(90,39)[1])
        for angle in range(-180,180,5):
            x,y=pointer_tip(angle,110)
            self.assertTrue(200<x<440 and 0<y<130)
            canvas=Mock()
            paint(canvas,Mock(),1,dict(Steering().view(0),angle=angle,needle=110),[])
            self.assertEqual(canvas.create_polygon.call_count,3)
            self.assertIn((x,y),[c.args[-2:] for c in canvas.create_polygon.call_args_list])

    def test_directional_highlights(self):
        from steering import paint_disc
        from gpu_scene import Scene
        for key,direction in [('A',(-1,0)),('D',(1,0)),('W',(0,-1)),('S',(0,1))]:
            a=Steering()
            a.add(0,key,0,0)
            view=a.view(0)
            scene=Scene([])
            paint_disc(scene,1,view)
            self.assertEqual(len(scene.items),2)
            base,glow=scene.items
            self.assertEqual(base[:4],glow[:4])
            self.assertEqual(tuple(glow[-2:]),direction)
            canvas=Mock()
            paint_disc(canvas,1,view)
            self.assertEqual(canvas.create_oval.call_count,3)
            self.assertEqual(canvas.create_arc.call_count,3)
            labels=Mock()
            paint(canvas,labels,1,view,key)
            self.assertFalse(any(c.args[2] in ('W','A','S','D') for c in labels.call_args_list))

    def test_diagonal_release_and_retap(self):
        a=Steering()
        a.add(0,'WA',0,0)
        self.assertEqual(a.view(0)['glows'],(1,0,1,0))
        a.add(.5,'W',0,0)
        left,_,front,_=a.view(.625)['glows']
        self.assertTrue(0<left<front<1)
        self.assertEqual(a.view(.75)['glows'][0],0)
        a.add(.8,'A',0,0)
        self.assertEqual(a.view(.8)['glows'][0],1)
        self.assertEqual(a.view(1.1)['glows'][2],0)

    def test_mouse_only_reach_and_live_override(self):
        from overlay import Dashboard
        from steering import DIAL_Y,needle_length
        panel=Dashboard()
        for t,dx,reach in [(0,2,31.6),(.1,15,68),(.2,30,110)]:
            panel.inputs(t,['D'],dx,0,0)
            self.assertAlmostEqual(panel.view(t)['steer']['needle'],reach)
        panel.report(.2,dict(last_speed=0,peak_speed=0,hops=[]))
        self.assertEqual(panel.view(.2)['steer']['needle'],0)
        for angle in range(360):
            x,y=pointer_tip(angle,needle_length(300))
            self.assertGreater(((x-320)/39)**2+((y-DIAL_Y)/(39*.39))**2,1)

    def test_speed_doubles_reach_in_every_direction(self):
        from steering import needle_length
        for angle in range(360):
            origin=pointer_tip(angle,0)
            short=math.dist(origin,pointer_tip(angle,needle_length(200)))
            long=math.dist(origin,pointer_tip(angle,needle_length(400)))
            self.assertAlmostEqual(long,2*short)
