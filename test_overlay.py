import unittest
from unittest.mock import Mock
from overlay import Dashboard, position, draw

def sample(gain=5,gap=None):
    return dict(last_speed=281,peak_speed=294,hops=[dict(delta=gain,ground_before_ms=gap)],
        model=dict(ideal_wish_angle_deg=88,mean_angle_error_deg=5,mean_abs_error_deg=5,
                   mean_possible_extra_ups_per_cmd=.2))

class Overlay(unittest.TestCase):
    def test_input(self):
        p=Dashboard()
        for i in range(20):
            p.inputs(i*.01,['D'],1,-2,0)
        v=p.view(.2)
        self.assertEqual(v['metrics'][0][1],'—')
        p.report(.21,dict(sample(),air_match=.75))
        self.assertEqual(p.view(.22)['metrics'][0][1],'75%')
        self.assertEqual(p.view(.6)['metrics'][0][1],'75%')
        p.report(.61,sample())
        self.assertEqual(p.view(.62)['metrics'][0][1],'75% last')
        self.assertEqual(v['source'],'INPUT ONLY')
        self.assertGreater(v['mouse'][0],0)
        p.inputs(3,[],0,0,0)
        self.assertEqual(p.view(3)['metrics'][0][1],'75% last')

    def test_chain_and_stale_data(self):
        p=Dashboard()
        p.report(1,sample())
        p.report(2,sample(-4,20))
        v=p.view(2)
        self.assertEqual(v['gains'],[5,-4])
        self.assertEqual(p.chain,2)
        self.assertIn('wide',v['cue'])
        self.assertIn('93.0° / 88.0°',[r[1] for r in v['metrics']])
        p.report(3,sample(0,300))
        self.assertEqual((p.chain,p.best_chain),(1,2))
        self.assertEqual(p.view(6)['source'],'LAST DEMO')
        self.assertEqual(p.view(6)['gains'],[5,-4,0])
        p.reset()
        self.assertEqual(p.best,294)
        self.assertIsNone(p.last_hop)

    def test_geometry_and_canvas(self):
        self.assertEqual(position((-1920,40,0,1120),300,400,'bottom-right'),(-316,704))
        p=Dashboard()
        for size in (.6,1,2):
            canvas=Mock()
            draw(canvas,p.view(0),size)
            self.assertTrue(canvas.create_text.called)
            p.report(0,sample())

class Integration(unittest.TestCase):
    def test_default_lifetime(self):
        import game_copilot as app
        from unittest.mock import patch
        with patch.dict(app.os.environ, {'OPENAI_API_KEY':'dummy'}, clear=True), patch.object(app.subprocess,'Popen') as start:
            child=start.return_value
            child.poll.return_value=None
            with self.assertRaises(RuntimeError):
                with app.managed_overlay():
                    self.assertTrue(start.call_args.args[0][-1].endswith('overlay.py'))
                    self.assertNotIn('OPENAI_API_KEY',start.call_args.kwargs['env'])
                    child.terminate.assert_not_called()
                    raise RuntimeError()
            child.terminate.assert_called_once()
            child.wait.assert_called_once()

    def test_disabled(self):
        import game_copilot as app
        from unittest.mock import patch
        with patch.dict(app.os.environ, {'CS_OVERLAY':'0'}), patch.object(app.subprocess,'Popen') as start:
            with app.managed_overlay():
                start.assert_not_called()

class CenterHUD(unittest.TestCase):
    def test_adjustment(self):
        from overlay import opacity, CORNERS
        self.assertEqual(CORNERS[0],'center')
        self.assertEqual(position((-1920,40,0,1120),640,320,'center'),(-1280,420))
        self.assertEqual(opacity(.9,{34}),.8)
        self.assertEqual(opacity(.8,{33}),.9)
        self.assertEqual(opacity(1,{33}),1)
        self.assertEqual(opacity(.2,{34}),.2)

    def test_open_center(self):
        canvas=Mock()
        panel=Dashboard()
        draw(canvas,panel.view(0),1)
        canvas.create_rectangle.assert_not_called()
        panel.report(0,sample())
        data=panel.view(0)
        draw(canvas,data,1)
        labels=set()
        for call in canvas.create_text.call_args_list:
            x,y=call.args
            self.assertTrue(abs(x-320)>100 or abs(y-160)>30)
            labels.add(call.kwargs['text'])
        for name,value,_ in data['metrics']:
            self.assertIn('\u2009'.join(name.upper()),labels)
        self.assertIn('UPS',labels)
        self.assertIn('TK',next(v for v in labels if 'DEMO +' in v))

    def test_ultrawide(self):
        from overlay import hud_scale
        self.assertEqual(hud_scale(3440,1440,1),hud_scale(2560,1440,1))
        self.assertGreater(hud_scale(3440,1440,1),1)
        self.assertLessEqual(hud_scale(800,600,2)*640,768)

    def test_demo_recovery(self):
        from overlay import refresh_demo
        from test_goldsrc import header,frame
        from goldsrc import LiveDemo
        from tempfile import TemporaryDirectory
        from pathlib import Path
        panel=Dashboard()
        demo=LiveDemo()
        with TemporaryDirectory() as folder:
            path=Path(folder)/'gc_start.dem'
            path.write_bytes(header()+frame(.01,ground=1))
            demo.resume=0
            refresh_demo(panel,demo,folder,1)
            self.assertEqual(panel.view(1)['source'],'DEMO + INPUT')
            draw(Mock(),panel.view(1),1)
            demo.poll=Mock(side_effect=RuntimeError('test failure'))
            self.assertEqual(refresh_demo(panel,demo,folder,2),2)
            self.assertEqual(panel.view(2)['source'],'INPUT ONLY')

class BufferedAir(unittest.TestCase):
    def test_landing_in_same_read(self):
        from goldsrc import Analyzer,State
        for length in (6,40):
            a=Analyzer()
            panel=Dashboard()
            for i in range(length+2):
                a.add(State(i*.01,i in (0,length+1),336,0,200,i,0,-250,10,250,10,514))
            r=a.report()
            self.assertEqual(r.get('air_match'),1 if length==40 else None)
            panel.report(1,r)
            panel.report(2,sample())
            values={k:v for k,v,_ in panel.view(2)['metrics']}
            self.assertEqual(values['Air A/D · 2s'],'100% last' if length==40 else '5/12 last')
            self.assertEqual(values['Last air A/D'],'100%' if length==40 else '5/12 turns')
            self.assertIn('Last air A/D',[k for k,_,_ in panel.view(5)['metrics']])

class HudLog(unittest.TestCase):
    def test_shared_reading(self):
        import game_copilot as app
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import time,json
        with TemporaryDirectory() as folder:
            recorder=app.Recorder(Path(folder))
            feed=app.HudFeed(recorder)
            row=dict(Dashboard().view(3),visible=True,at=time.monotonic(),demo='gc_private.dem',demo_ms=234)
            def stream():
                yield 'HUD:'+json.dumps(row)
                self.assertIsNone(feed.snapshot(row['at']+1))
                snap=feed.snapshot(0)
                self.assertNotIn('demo',snap)
                self.assertEqual(snap['demo_ms'],234)
                recorder.start('space')
                saved=json.loads((recorder.folder/'overlay.jsonl').read_text(encoding='utf8'))
                self.assertEqual(saved['metrics'],snap['metrics'])
                self.assertEqual(saved['metrics'][0][1],'—')
                self.assertEqual(saved['demo'],row['demo'])
                recorder.close()
            feed.read(stream())
            self.assertIsNone(feed.snapshot(0))

class RollingWindow(unittest.TestCase):
    def test_three_short_hops_and_stop(self):
        from goldsrc import Analyzer,State
        a=Analyzer()
        panel=Dashboard()
        for jump in range(3):
            for i in range(6):
                # 20ms demo spacing, 10ms command. Ground and first air excluded.
                a.add(State(jump*.12+i*.02,i==5,250,0,100,i,0,-250,10,250,10,512))
            r=a.report()
            self.assertEqual(r['eligible_turns'],4*(jump+1))
            self.assertEqual(r['tested'],0)
            panel.report(jump,r)
            self.assertEqual(panel.view(jump)['metrics'][0][1],['4/12','8/12','100%'][jump])
        self.assertEqual(panel.view(20)['metrics'][0][1],'100% last')
        self.assertEqual(panel.view(20)['source'],'LAST DEMO')
        panel.reset()
        self.assertEqual(panel.view(20)['metrics'][0][1],'—')

    def test_buffered_run_and_idle(self):
        from goldsrc import Analyzer,State
        a=Analyzer()
        for i in range(230):
            a.add(State(i*.01,i>=13,250,0,0,i,0,-250,10,250,10,512))
        r=a.report()
        self.assertEqual(r['eligible_turns'],0)
        self.assertNotIn('air_match',r)
        self.assertEqual(r['last_air_match'],1)

class ClearCenter(unittest.TestCase):
    def test_center_is_fixed(self):
        from overlay import layout
        for w,h in [(800,600),(1702,1167),(1920,1080),(3440,1440)]:
            for zoom in (.6,1,2):
                args=((0,0,w,h),'center',zoom)
                s,x,y,width,height=layout(*args,False)
                self.assertEqual(layout(*args,True),(s,x,y,width,height))
                self.assertLessEqual(abs(2*x+width-w),1)
                self.assertLessEqual(abs(2*y+height-h),1)
                self.assertLess(y+height,h-12-66*s)

    def test_clear_zone_including_bursts(self):
        from unittest.mock import patch
        panel=Dashboard()
        panel.inputs(.1,['A'],-9,1,0)
        panel.report(.1,sample())
        for delta in (-60,60):
            c=Mock()
            data=dict(panel.view(.1),effect=(.1,delta),halo=(.1,(-1,True,0)))
            with patch('overlay.time.monotonic',return_value=.28):
                draw(c,data,1,center=True)
            cx=320
            for name,args,kw in c.method_calls:
                if name=='move':
                    cx+=args[1]
                elif name.startswith('create_'):
                    xs,ys=args[::2],args[1::2]
                    dx=max(0,min(xs)-cx,cx-max(xs))
                    dy=max(0,min(ys)-320,320-max(ys))
                    self.assertGreaterEqual(dx*dx+dy*dy,190**2)
            self.assertEqual(cx,400)

    def test_no_local_paint(self):
        from unittest.mock import patch
        data=dict(Dashboard().view(0),effect=(0,40),halo=(0,(1,True,0)))
        with patch('overlay.hop_fx.paint') as paint, patch('overlay.harmony.halo') as halo:
            for center in (False,True):
                draw(Mock(),data,1,center)
            paint.assert_not_called()
            halo.assert_not_called()

class LowSpeedHud(unittest.TestCase):
    def test_high_sync_is_not_success(self):
        from overlay import AMBER
        p=Dashboard()
        p.report(1,dict(sample(),air_match=1,last_speed=40))
        p.issue='Low speed. Build a running start before jumping.'
        v=p.view(1)
        self.assertEqual(v['cue'],p.issue)
        self.assertIn(('Air A/D · 2s','100%',AMBER),v['metrics'])
        self.assertIn(('Air change','+5.0 UPS',AMBER),v['metrics'])

class TextRecap(unittest.TestCase):
    def test_only_two_text_lines(self):
        from overlay import draw_recap
        c=Mock()
        c.bbox.return_value=(20,10,310,40)
        draw_recap(c,dict(stats="3 hops",cue="Try wider turns"),1920,1080,1)
        c.create_rectangle.assert_not_called()
        self.assertEqual([call.kwargs['text'] for call in c.create_text.call_args_list],
                         ['3 hops','Try wider turns'])
        p=Dashboard()
        data=p.view(0)
        draw(c,data,1,True)
        self.assertNotIn(data['cue'],[call.kwargs['text'] for call in c.create_text.call_args_list])

class JumpPulse(unittest.TestCase):
    def test_direction_and_hold(self):
        for binding,sign in [('up',1),('down',-1)]:
            p=Dashboard()
            p.jump=binding
            p.inputs(0,(),0,0,-sign)
            self.assertIsNone(p.view(0)['jump_age'])
            p.inputs(1,(),0,0,sign)
            self.assertEqual(p.view(1)['jump_age'],0)
            self.assertIsNone(p.view(1.33)['jump_age'])
        p=Dashboard()
        p.jump='space'
        for t in (0,.5):
            p.inputs(t,('space',),0,0,0)
        self.assertIsNone(p.view(.5)['jump_age'])
        p.inputs(.6,(),0,0,0)
        p.inputs(.7,('space',),0,0,0)
        c=Mock()
        draw(c,p.view(.79),1)
        self.assertGreater(c.create_oval.call_count,12)
        for call in c.create_oval.call_args_list:
            if call.kwargs.get("tags")=="steering_disc": continue
            self.assertLessEqual(call.args[2]-320,31)
        self.assertFalse(any('Wheel' in call.kwargs['text'] for call in c.create_text.call_args_list))

class RendererRecovery(unittest.TestCase):
    def test_only_stalled_visible_gpu_falls_back(self):
        from overlay import stalled
        self.assertTrue(stalled(True,True,10,1,6))
        self.assertFalse(stalled(True,True,10,9,1))
        self.assertFalse(stalled(True,True,10,1,9))
        self.assertFalse(stalled(True,False,10,1,1))
        self.assertFalse(stalled(False,True,10,1,1))

class InputMusic(unittest.TestCase):
    def test_preview_without_demo(self):
        from overlay import live_view
        from evolving import Landings
        p=Dashboard()
        p.jump='down'
        audio=Mock()
        for t in (0,.03,.07,.52,1.04):
            p.inputs(t,[],0,0,-1,audio,.7)
        self.assertEqual(audio.play.call_count,3)
        audio.play.assert_called_with('input',.7)
        view=live_view(p,Landings(),1.05,False)
        self.assertTrue(view['fire'])
        self.assertEqual(view['rain'],3)
        self.assertEqual(view['source'],'INPUT ONLY')
        self.assertFalse(view['gains'])
        p.report(1.1,sample())
        p.inputs(1.6,[],0,0,-1,audio,.7)
        self.assertEqual(audio.play.call_count,4)
        audio.play.assert_called_with(None,.7)
        self.assertFalse(p.view(1.6)['fire'])

    def test_strafe_key_down_without_mouse(self):
        from harmony import Instrument
        audio=Mock()
        p=Dashboard()
        player=Instrument()
        for i,key in enumerate(('A','A','','D','D')):
            p.inputs(i*.02,list(key),0,0,0,audio,.6)
        self.assertEqual([c.args[0] for c in audio.gesture.call_args_list],[-1,1])
        for side in (-1,1):
            player=Instrument()
            player.strafe(side)
            samples=list(player.space.render([0.]*1800))
            self.assertEqual(player.cursor,0)
            energy=[sum(row[ch]**2 for row in samples) for ch in (0,1)]
            self.assertGreater(energy[side>0],energy[side<0])
