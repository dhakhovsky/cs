import unittest
from array import array
from harmony import Gesture, Instrument
from evolving import Synth
from overlay import Dashboard

class MusicalHud(unittest.TestCase):
    def test_action(self):
        g=Gesture()
        self.assertEqual(g.update(0,-1,-1),(-1,True,0))
        self.assertIsNone(g.update(.01,-1,-1))
        self.assertIsNone(g.update(.1,1,-1))
        self.assertEqual(g.update(.16,1,-1),(1,False,1))
        self.assertEqual(g.update(.19,1,1),(1,True,1))
        self.assertEqual(g.update(2,-1,-1),(-1,True,0))
    def test_chord(self):
        i=Instrument()
        i.landing(10)
        self.assertEqual(len(i.notes),4)
        i.landing(10)
        i.notes.clear()
        i.landing(10)
        self.assertEqual(len(i.notes),6)
        i.landing(-20)
        self.assertEqual(i.streak,0)
    def test_halo(self):
        p=Dashboard()
        event=p.inputs(0,['A'],-25,0,0)
        self.assertEqual(p.view(0)['halo'],(0,event))
        self.assertIsNone(p.view(.4)['halo'])
    def test_mix(self):
        a=Synth()
        peak=0
        for i in range(100):
            if i%14==0:a.change(60)
            if i%5==0:a.instrument.gesture((1,True,i%16))
            if i==40:a.cut()
            peak=max(peak,max(map(abs,array('h',a.block(1)))))
        self.assertTrue(4000<peak<32767)
        for _ in range(72):a.block(.75)
        self.assertFalse(any(a.block(.75)))

    def test_glass_and_room(self):
        a=Synth()
        a.instrument.sparkle(True)
        notes=list(a.instrument.notes)[::2]
        self.assertTrue(notes[0][0]<notes[1][0]<notes[2][0])
        self.assertTrue(any(a.block(.8)))
        for _ in range(18):
            a.block(.8)
        tail=array('h',a.block(.8))
        self.assertTrue(any(tail))
        self.assertNotEqual(tail[::2],tail[1::2])
        for _ in range(51):
            a.block(.8)
        self.assertFalse(any(a.block(.8)))

    def test_swell_and_descent(self):
        a=Synth()
        a.change(20)
        self.assertTrue(a.instrument.space.voices)
        notes=list(a.instrument.notes)[-7::2][:3]
        self.assertTrue(notes[0][0]>notes[1][0]>notes[2][0])
