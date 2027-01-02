import os
import unittest
import math
import time
from gpu_scene import Scene,GLYPHS
from overlay import Dashboard,draw,layout,CORNERS
from score import Ensemble,chord

class Graphics(unittest.TestCase):
    def test_batches(self):
        hud=Dashboard()
        hud.jump='up'
        hud.inputs(1,['A'],-32,4,1)
        hud.burst(1,20)
        data=dict(hud.view(1.1),alpha=.6,intensity=1,rain=6,zoom=1,
                  summary=dict(stats='3 hops',cue='Build speed.'))
        scene=Scene([28]*len(GLYPHS))
        for corner in CORNERS:
            scene.frame((-1920,0,0,1080),corner,data,1.1,0,layout,draw)
            batches=list(scene.batches(1920,1080,data['fire'],1.1,1))
            self.assertEqual(sum(n for buf,n in batches[:2]),1536)
            for buf,count in batches:
                self.assertLessEqual(count,1024)
                self.assertEqual(4*len(buf),16+48*count)
                self.assertTrue(all(math.isfinite(v) for v in buf))
            self.assertTrue({0,2,3,6,7,8}.issubset({v[8] for v in scene.items}))
            self.assertTrue(all(v[8]!=4 for v in scene.items))
            self.assertEqual(sum(n for _,n in scene.batches(1920,1080,data['fire'],1.1,0)),len(scene.items))

    def test_arrangement(self):
        self.assertEqual(chord(0),chord(1))
        self.assertEqual(len({chord(i) for i in range(16)}),8)
        band=Ensemble()
        band.landing(0,25,4,.43)
        self.assertLess(band.beat,.54)
        self.assertEqual(len(band.voices),2)
        band.strafe(69,-1)
        left,right=[0.]*30000,[0.]*30000
        band.mix(left,right)
        self.assertNotEqual(left,right)
        self.assertEqual(len(band.voices),0)

    @unittest.skipUnless(os.name=='nt','Windows D3D11 hardware required')
    def test_device(self):
        from dx11 import Renderer
        gpu=Renderer()
        try:
            gpu.start()
            gpu.probe()
        finally:
            gpu.close()

    def test_live_sampler_payload(self):
        from overlay import live_view
        from evolving import Landings
        p=Dashboard()
        a=Landings()
        data=live_view(p,a,1,True,summary=None,zoom=1,alpha=.6,intensity=1)
        self.assertEqual(data['rain'],3)
        self.assertEqual(data['renderer'],'DX11')
        scene=Scene([52]*len(GLYPHS))
        for legacy in (False,True):
            if legacy:
                del data['rain']
            scene.frame((0,0,1920,1080),'center',data,1,0,layout,draw)
            self.assertTrue(scene.items)

    def test_latest_snapshot(self):
        import multiprocessing as mp
        import queue
        from overlay import LatestFrame
        ctx=mp.get_context('spawn')
        slot=LatestFrame(ctx)
        slot.put_nowait(False)
        child=ctx.Process(target=slot.put_nowait,args=({'speed':319},))
        child.start()
        child.join(8)
        self.assertEqual(child.exitcode,0)
        self.assertEqual(slot.get(timeout=.1),{'speed':319})
        with self.assertRaises(queue.Empty):
            slot.get_nowait()
        slot.put_nowait(None)
        self.assertIsNone(slot.get_nowait())

    def test_audio_blocks(self):
        from evolving import Synth
        a,b=Synth(),Synth()
        for player in (a,b):
            player.age=0
            player.target=.5
        self.assertEqual(a.block(.5),b.block(.5,240)+b.block(.5,240))

    def test_composition_failure(self):
        from unittest.mock import patch
        from dx11 import Renderer
        gpu=Renderer()
        with patch.dict(os.environ,CS_PRESENT='auto'), patch('dx11.Composition') as factory:
            factory.return_value.start.side_effect=OSError('unavailable')
            gpu.enable_composition()
            factory.return_value.close.assert_called_once()
            self.assertIsNone(gpu.composition)

    @unittest.skipUnless(os.name=='nt','Windows compositor required')
    def test_flip_chain(self):
        from dx11 import Renderer
        from unittest.mock import patch
        gpu=Renderer()
        try:
            gpu.start()
            gpu.probe()
            with patch.dict(os.environ,CS_PRESENT='auto'):
                gpu.enable_composition()
            for w in (128,128,256):
                gpu.present((0,0,w,64),dict(fire=[],intensity=0),0,show=False)
                self.assertIsNotNone(gpu.composition)
                self.assertEqual(gpu.geometry,(w,64))
        finally:
            gpu.close()

    def test_live_jump_audio_precedes_demo_without_duplicate(self):
        from unittest.mock import Mock, call
        from types import SimpleNamespace
        from overlay import refresh_demo
        from test_overlay import sample
        from evolving import Landings
        p=Dashboard()
        p.jump='up'
        p.report(1,sample())
        audio=Mock()
        for t in (1.01,1.04,1.08):
            p.inputs(t,[],0,0,1,audio,.6)
        audio.play.assert_called_once_with(None,.6)
        tracker=Landings()
        tracker.cues.extend([None,(3,4)])
        demo=SimpleNamespace(parser=None,poll=lambda *a,**kw:sample())
        refresh_demo(p,demo,None,1.12,tracker,audio,.6)
        self.assertEqual(audio.play.call_args_list,[call(None,.6),call((3,4),.6)])
        tracker.cues.append(None)
        refresh_demo(p,demo,None,1.55,tracker,audio,.6)
        self.assertEqual(audio.play.call_count,3)
