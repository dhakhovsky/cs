import unittest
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
        for speed,length in [(0,26),(200,74),(250,86),(300,98),(350,110),(500,110),(100,50)]:
            panel.report(0,dict(last_speed=speed,peak_speed=speed,hops=[]))
            steer=panel.view(0)['steer']
            self.assertAlmostEqual(steer['needle'],length)
            canvas=Mock()
            paint(canvas,Mock(),1,steer,['D'])
            self.assertIn(project(0,length,LIFT),[c.args[-2:] for c in canvas.create_polygon.call_args_list])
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
            x,y=project(angle,110,LIFT)
            self.assertTrue(200<x<440 and 0<y<130)
            canvas=Mock()
            paint(canvas,Mock(),1,dict(Steering().view(0),angle=angle,needle=110),[])
            self.assertEqual(canvas.create_polygon.call_count,1)
            self.assertIn((x,y),[c.args[-2:] for c in canvas.create_polygon.call_args_list])

    def test_independent_side_discs_and_reversal(self):
        from steering import discs
        from gpu_scene import Scene
        a=Steering()
        a.add(0,'A',0,0)
        self.assertEqual(a.view(0)['discs'],(0,0))
        self.assertAlmostEqual(a.view(.0325)['discs'][0],.5)
        a.add(.1,'AD',0,0)
        a.add(.2,'D',0,0)
        self.assertAlmostEqual(a.view(.325)['discs'][0],.5)
        a.add(.325,'AD',0,0)
        self.assertAlmostEqual(a.view(.325)['discs'][0],.5)
        view=a.view(.45)
        scene=Scene([])
        discs(scene,1,view)
        self.assertEqual([row[0] for row in scene.items],[320,182,458])
        self.assertTrue(all(row[8]==6 and row[3]<row[2]*.4 for row in scene.items))
        labels=Mock()
        paint(Mock(),labels,1,view,'WASD')
        self.assertFalse(any(c.args[2] in ('W','A','S','D') for c in labels.call_args_list))
        a.add(.5,'',0,0)
        self.assertEqual(a.view(.76)['discs'],(0,0))

    def test_side_disc_size_tracks_opacity(self):
        from steering import discs
        from gpu_scene import Scene
        for key in ('A','D'):
            a=Steering()
            def frame(t):
                scene=Scene([])
                discs(scene,1,a.view(t))
                self.assertEqual(scene.items[0][2],78)
                return [(row[2],row[7]) for row in scene.items[1:]]
            a.add(0,key,0,0)
            self.assertEqual(frame(0),[])
            self.assertEqual(frame(.0325),[(18,.39)])
            self.assertEqual(frame(.1),[(36,.78)])
            a.add(.25,'',0,0)
            self.assertEqual(frame(.375),[(18,.39)])
            self.assertEqual(frame(.5),[])

    def test_mouse_only_reach_and_live_override(self):
        from overlay import Dashboard
        from steering import DIAL_Y,needle_length
        panel=Dashboard()
        for t,dx,reach in [(0,2,31.6),(.1,15,68),(.2,30,110)]:
            panel.inputs(t,['D'],dx,0,0)
            self.assertAlmostEqual(panel.view(t)['steer']['needle'],reach)
        panel.report(.2,dict(last_speed=0,peak_speed=0,hops=[]))
        self.assertEqual(panel.view(.2)['steer']['needle'],26)
        for angle in range(360):
            x,y=project(angle,needle_length(300),LIFT)
            self.assertGreater(((x-320)/39)**2+((y-DIAL_Y)/(39*.39))**2,1)
