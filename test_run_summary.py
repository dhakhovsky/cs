import unittest
from goldsrc import State
from evolving import Landings


class Recap(unittest.TestCase):
    def setUp(self):
        self.a = Landings()
        for i, (z, x) in enumerate([(0,200),(210,210),(-150,240),(220,225),(-180,225),(0,225)]):
            self.a.add(State(i*.08,z==0,x,0,z,0,0,0,10,250,10,0))
        self.r = self.a.runs
        self.now = self.r.landed + 1

    def test_rebound_and_timeout(self):
        self.assertIsNone(self.r.view(self.now-.5))
        result = self.r.view(self.now)
        self.assertIn('2 hops',result['stats'])
        self.assertIn('Net +15.0',result['stats'])
        self.assertIn('between hops',result['cue'])
        self.assertNotIn('A/D',result['stats'])
        self.assertIsNone(self.r.view(self.now+7))

    def test_cue_priority(self):
        self.r.turns = 12
        self.assertIn('Switch',self.r.view(self.now)['cue'])
        self.r.cap = dict(assumed_limit=300)
        self.assertIn('300 UPS',self.r.view(self.now)['cue'])

    def test_relaunch_and_reset(self):
        self.a.add(State(.48,False,230,0,200,0,0,0,10,250,10,0))
        self.assertIsNone(self.r.view(self.now))
        self.a.add(None)
        self.assertEqual(self.a.runs.count,0)

    def test_stop_preserves_recap_until_next_recording(self):
        first = self.a.prev
        self.a.add(None)
        self.assertIsNotNone(self.a.summary(self.now))
        self.a.add(first)
        self.assertIsNone(self.a.summary(self.now))

class Progress(unittest.TestCase):
    def hop(self,a,t,x,speed,travel):
        for i,z in enumerate([0,210,-150,0]):
            a.add(State(t+i*.08,z==0,speed+2*i,0,z,0,0,0,10,250,10,0,
                        (x+travel*(i-1)/2,0,i*50)))

    def test_slow_positive(self):
        a=Landings()
        for i in range(3):
            self.hop(a,.32*i,0,20,3)
        self.assertEqual(a.events,[4]*3)
        self.assertEqual(a.cues[-1],(0,0))
        self.assertEqual(a.runs.streak,0)
        self.assertIn('Low speed',a.summary(a.runs.landed+1)['cue'])

    def test_returning_to_origin(self):
        a=Landings()
        self.hop(a,0,0,240,40)
        self.hop(a,.32,40,250,-40)
        self.assertIn('Widen',a.runs.issue)
        self.assertEqual(a.cues[-1],(0,0))

    def test_forward_and_loss(self):
        a=Landings()
        for i in range(3):
            self.hop(a,.32*i,60*i,310+5*i,48)
        self.assertEqual(a.runs.streak,3)
        self.hop(a,.96,180,190,40)
        self.assertIn('Momentum',a.runs.issue)
        self.assertLess(a.cues[-1][1],0)
        self.assertEqual(a.runs.streak,0)
