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
