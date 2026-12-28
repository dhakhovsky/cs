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
        self.assertEqual(v['metrics'][0][1],'100%')
        self.assertEqual(v['source'],'INPUT ONLY')
        self.assertGreater(v['mouse'][0],0)
        p.inputs(3,[],0,0,0)
        self.assertEqual(p.view(3)['metrics'][0][1],'—')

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
        self.assertEqual(p.view(6)['source'],'INPUT ONLY')
        self.assertEqual(p.view(6)['gains'],[])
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
