import unittest
from unittest.mock import Mock
from overlay import Dashboard
import hop_fx as fx

class Feedback(unittest.TestCase):
    def test_audio(self):
        from evolving import Synth,BLOCK
        from array import array
        a=Synth()
        a.change(0)
        block=array('h',a.block(.75))
        self.assertGreater(max(block),2000)
        for d in [60,-60,10,-10,0]:
            phase=a.phase
            a.change(d)
            self.assertEqual(phase,a.phase)
            for i in range(20):
                samples=array('h',a.block(1))
                self.assertEqual(len(samples),BLOCK*2)
                self.assertLess(max(map(abs,samples)),20000)
            self.assertAlmostEqual(a.tone,d/60,places=3)
        for i in range(232):
            a.block(.75)
        self.assertFalse(any(a.block(.75)))

    def test_rebound(self):
        from evolving import Landings
        from goldsrc import State
        a=Landings()
        for i,(z,x) in enumerate([(0,200),(210,210),(-150,240),(220,225),(-180,225),(0,225)]):
            a.add(State(i*.08,z==0,x,0,z,0,0,0,10,250,10,0))
            a.add(a.prev)
        self.assertEqual(a.events,[30,0])
        self.assertEqual(a.cues,[None,(30,30),None,(0,-15)])

    def test_screen_edges(self):
        for sign in (-1,1):
            for amount in (10,20,60):
                self.assertAlmostEqual(fx.strength(sign*amount),amount/60)
                canvas=Mock()
                fx.paint(canvas,1,amount*sign,.12,1)
                self.assertGreater(len(canvas.create_line.call_args_list),10)
                for call in canvas.create_line.call_args_list:
                    for x,y in zip(call.args[::2],call.args[1::2]):
                        self.assertTrue(0<=x<=640 and 0<=y<=320)
                        self.assertTrue(abs(x-320)>100 or abs(y-160)>50)
        canvas=Mock()
        for value,t,visual in [(0,.1,1),(60,.1,0),(60,.5,1)]:
            fx.paint(canvas,1,value,t,visual)
        canvas.create_line.assert_not_called()

    def test_fresh_hop_only(self):
        p=Dashboard()
        def report(t,*deltas):
            p.report(t,dict(peak_speed=325,last_speed=225,hops=[
                dict(delta=d,ground_before_ms=30) for d in deltas]))
        report(1,40,-30)
        self.assertEqual(p.view(1.1)['effect'],(1,-30))
        report(1.2)
        self.assertIsNone(p.view(1.6)['effect'])
        report(2,30,0)
        self.assertIsNone(p.view(2)['effect'])
        report(3,10)
        p.reset()
        self.assertIsNone(p.view(3)['effect'])

class CapWarning(unittest.TestCase):
    def test_double_buzz(self):
        from evolving import Synth
        from array import array
        a=Synth()
        a.cut()
        peaks=[max(map(abs,array('h',a.block(1)))) for _ in range(20)]
        self.assertGreater(peaks[1],15000)
        self.assertEqual(peaks[6],0)
        self.assertGreater(peaks[10],15000)
        self.assertEqual(max(peaks[17:]),0)
        a.cut()
        self.assertFalse(any(a.block(0)))

    def test_sparse_launch_and_repeat(self):
        from goldsrc import State,Analyzer
        from overlay import refresh_demo
        from types import SimpleNamespace
        a=Analyzer()
        for i,(speed,vz) in enumerate([(315,-210),(242,220),(320,170),(241,150)]):
            a.add(State(i*.04,False,speed,0,vz,0,0,0,10,320,10,0))
        r=a.report()
        self.assertEqual(len(r['possible_penalties']),1)
        audio=Mock()
        panel=Dashboard()
        demo=SimpleNamespace(poll=Mock(side_effect=[r,None]))
        refresh_demo(panel,demo,None,1,audio=audio,volume=.5)
        refresh_demo(panel,demo,None,1.1,audio=audio,volume=.5)
        audio.cut.assert_called_once_with(.5)
        self.assertIn('Possible speed cap',panel.view(1.1)['cue'])
        self.assertNotIn('Possible speed cap',panel.view(2.4)['cue'])

class SpeedLoss(unittest.TestCase):
    def test_ground_loss_outweighs_air_gain(self):
        from evolving import Landings
        from goldsrc import State
        a=Landings()
        for i,(z,x) in enumerate([(0,260),(220,260),(-170,280),(0,280),
                                  (210,250),(-170,260),(0,260)]+[(0,200)]*7+
                                 [(210,200),(-170,210),(0,210)]):
            a.add(State(i*.08,z==0,x,0,z,0,0,0,10,250,10,0))
        self.assertEqual(a.events,[20,10,10])
        self.assertEqual(a.cues,[None,(20,20),None,(10,-20),None,(10,10)])

    def test_loss_escalates_and_resets(self):
        from evolving import Synth
        a=Synth()
        a.change(-1)
        first=a.loss_strength
        samples=[]
        for i in range(480):
            a.age=.04+i/24000
            samples.extend(a.loss_sound())
        self.assertGreater(max(map(abs,samples)),.22)
        a.change(-1)
        self.assertGreater(a.loss_strength,first)
        self.assertEqual(a.instrument.streak,0)
        a.change(1)
        self.assertEqual(a.losses,0)
        a.change(-1)
        a.age=2
        a.change(-1)
        self.assertEqual(a.losses,1)

    def test_independent_parts(self):
        from evolving import Synth
        a=Synth()
        a.change(10,-20)
        self.assertGreater(a.target,0)
        self.assertEqual(a.losses,1)
        self.assertEqual(a.instrument.streak,0)
        self.assertTrue(any(a.block(1)))

class Fireworks(unittest.TestCase):
    def test_peripheral_bloom(self):
        canvas=Mock()
        fx.fireworks(canvas,1920,1080,36,.1,1,123)
        for call in canvas.create_line.call_args_list:
            self.assertEqual(call.args[:2],fx.burst_origin(1920,1080,123))
        canvas.reset_mock()
        fx.fireworks(canvas,1920,1080,36,5.4,1,123)
        calls=canvas.create_line.call_args_list
        start=fx.burst_origin(1920,1080,123)[0]
        self.assertTrue(any((c.args[2]-960)*(start-960)<0 for c in calls))

    def test_gpu_and_fallback_origins_agree(self):
        from gpu_scene import Scene
        scene=Scene([])
        sides=0
        for seed in range(100):
            x,y=fx.burst_origin(1920,1080,seed)
            side=abs(x-960)>.3*1920
            sides+=side
            self.assertTrue(side or abs(y-540)>.3*1080)
            at=seed/1000
            for buf,_ in scene.batches(1920,1080,[(at,36)],at+.1,1):
                self.assertAlmostEqual(buf[4],x,places=3)
                self.assertAlmostEqual(buf[5],y,places=3)
        self.assertTrue(65<sides<95)

    def test_no_burst(self):
        for delta,age,level in [(0,.2,1),(-8,.2,1),(30,.2,0),(30,9.01,1)]:
            c=Mock()
            fx.fireworks(c,1280,720,delta,age,level,3)
            c.create_line.assert_not_called()

class StreakRain(unittest.TestCase):
    def test_slow_fade_and_partial_recovery(self):
        trail=fx.RainTrail()
        self.assertEqual(trail.update(0,0),())
        self.assertEqual(trail.update(6,1),(1,)*4)
        self.assertGreater(min(trail.update(0,2)),.9)
        self.assertEqual(trail.update(0,5.5),(.5,)*4)
        self.assertEqual(trail.update(3,5.5),(1,.5,.5,.5))
        self.assertEqual(trail.update(0,10),(.5,))
        self.assertEqual(trail.update(0,14.5),())

    def test_fade_keeps_gpu_stream_geometry(self):
        from gpu_scene import Scene,GLYPHS
        def render(alpha):
            scene=Scene([40]*len(GLYPHS))
            scene.depth=1
            fx.rain(scene,1920,1080,1,3,2,1,levels=(alpha,))
            return scene.items
        full,half=render(1),render(.5)
        self.assertTrue(full)
        self.assertEqual(len(full),len(half))
        for a,b in zip(full,half):
            self.assertEqual(a[:7],b[:7])
            self.assertAlmostEqual(a[7]/2,b[7])

    def test_stable_bands(self):
        for w,h,scale in [(1920,1080,1),(1024,768,.8),(3440,1440,2)]:
            previous=set()
            for streak in range(3,10):
                canvas=Mock()
                fx.rain(canvas,w,h,scale,streak,2,1)
                points={c.args for c in canvas.create_text.call_args_list}
                self.assertTrue(previous < points)
                left=min(x for x,y in points)
                right=max(x for x,y in points)
                self.assertLess(left,.06*w)
                self.assertGreater(right,.94*w)
                inset=max(min(x,w-x) for x,y in points)
                self.assertLess(inset,.39*w)
                for side in (-1,1):
                    offsets=[min(x,w-x)/w for x,y in points if (x-w/2)*side>0]
                    self.assertLess(min(offsets),.012)
                    self.assertAlmostEqual(max(offsets),.03+.06*(streak-3),delta=.012)
                if previous:
                    self.assertGreater(inset,max(min(x,w-x) for x,y in previous))
                else:
                    self.assertLess(inset,.03*w)
                previous=points

    def test_net_streak(self):
        from run_summary import Runs
        from types import SimpleNamespace
        r=Runs()
        for t,speed in enumerate([250,260,270,269],1):
            r.land(SimpleNamespace(speed=speed),10,t)
            self.assertEqual(r.rain(t+.1),3 if t==3 else 0)
            self.assertEqual(r.rain(t+.7),0)

    def test_edge_rain(self):
        c=Mock()
        fx.rain(c,1920,1080,1,2,1,1)
        fx.rain(c,1920,1080,1,7,1,0)
        c.create_text.assert_not_called()
        fx.rain(c,1920,1080,1,3,1,1)
        n=c.create_text.call_count
        self.assertGreater(n,0)
        c.reset_mock()
        fx.rain(c,1920,1080,1,9,1,1)
        self.assertGreater(c.create_text.call_count,n)
        for call in c.create_text.call_args_list:
            x,y=call.args
            self.assertGreater((x-960)**2+(y-540)**2,204**2)

class LongFade(unittest.TestCase):
    def test_overlap_and_decay(self):
        p=Dashboard()
        p.report(1,dict(peak_speed=300,last_speed=280,hops=[]))
        p.burst(1,20)
        p.burst(1.5,30)
        self.assertEqual(p.view(2.6)['fire'],[(1,20)])
        p.burst(5,-10)
        self.assertEqual(p.view(9.95)["fire"],[(1,20)])
        self.assertGreater(fx.fire_alpha(5),fx.fire_alpha(8))
        self.assertEqual(fx.fire_alpha(9),0)
        p.burst(10,20)
        self.assertFalse(p.view(10)["fire"])
        p.burst(11,30)
        self.assertEqual(p.view(11)["fire"],[(11,30)])
        c=Mock()
        fx.fireworks(c,1920,1080,30,7.3,1,123)
        self.assertTrue(c.create_line.called)
        self.assertTrue(all(call.kwargs['stipple']=='gray12' for call in c.create_line.call_args_list))

    def test_silver_slow_start(self):
        self.assertLess(fx.bloom(.1),.04)
        self.assertAlmostEqual(fx.bloom(.5),.5)
        c=Mock()
        fx.fireworks(c,1920,1080,30,1.3,1,123)
        self.assertTrue(c.create_oval.called)
        for _,args,kw in c.method_calls:
            color=kw['fill']
            self.assertEqual(color[1:3],color[3:5])
            self.assertEqual(color[3:5],color[5:])

    def test_staggered_twinkles(self):
        pulses=[fx.glint(i/60,.4,1,.9) for i in range(60)]
        self.assertGreater(max(pulses),.98)
        self.assertEqual(min(pulses),0)
        self.assertEqual(fx.glint(0,.4,4,.9),0)
        self.assertEqual(fx.glint(0,1,1,.9),0)
        c=Mock()
        fx.fireworks(c,1920,1080,36,1.3,1,123)
        self.assertTrue(c.create_polygon.called)
        self.assertTrue(any(max(call.args[::2])-min(call.args[::2])>10
                            for call in c.create_polygon.call_args_list))

class Playback(unittest.TestCase):
    def test_strafe_does_not_replace_completion_handle(self):
        import ctypes as C
        from collections import deque
        from unittest.mock import patch
        from evolving import Audio
        audio=Audio.__new__(Audio)
        audio.running=True
        audio.volume=.6
        audio.pending=deque()
        audio.alerts=deque()
        audio.gestures=deque()
        kernel,api=Mock(),Mock()
        kernel.CreateEventW.return_value=12345
        def opened(ptr,*args):
            ptr._obj.value=1
            audio.gestures.append(-1)
            return 0
        api.waveOutOpen.side_effect=opened
        api.waveOutPrepareHeader.return_value=0
        def write(handle,ptr,size):
            ptr._obj.flags=16
            return 0
        api.waveOutWrite.side_effect=write
        def wait(handle,timeout):
            self.assertEqual(handle.value,12345)
            audio.running=False
            return 0
        kernel.WaitForSingleObject.side_effect=wait
        with patch.object(C,'WinDLL',create=True,side_effect=[api,kernel,Mock(AvSetMmThreadCharacteristicsW=Mock(return_value=0))]), \
             patch('score.warm'),patch('harmony.warm_notes'):
            audio.stream()
        self.assertEqual(api.waveOutWrite.call_count,4)
        self.assertEqual(kernel.CloseHandle.call_args.args[0].value,12345)
