import unittest
from unittest.mock import Mock
from overlay import Dashboard
import hop_fx as fx

class Feedback(unittest.TestCase):
    def test_linear_both_signs(self):
        for sign in (-1,1):
            source=fx.waveform(sign>0)
            self.assertEqual(len(source),int(fx.RATE*fx.DURATION))
            for value in range(0,61,5):
                amount=fx.strength(sign*value)
                self.assertAlmostEqual(amount,value/60)
                peak=max(map(abs,fx.pcm(source,amount,.5)))
                self.assertAlmostEqual(peak,32767*fx.PEAK*.5*amount,delta=.51)
            self.assertEqual(fx.strength(sign*90),1)
            self.assertFalse(any(fx.pcm(source,1,0)))

    def test_screen_edges(self):
        for sign in (-1,1):
            for amount in (10,20,60):
                canvas=Mock()
                fx.paint(canvas,1,amount*sign,.12,1)
                points=canvas.create_line.call_args_list[0].args
                self.assertAlmostEqual(abs(points[3]-points[1]),130*amount/60)
                for call in canvas.create_line.call_args_list:
                    self.assertTrue(all(x<104 or x>536 for x in call.args[::2]))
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
