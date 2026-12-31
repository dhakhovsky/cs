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
        for _ in range(182):a.block(.75)
        self.assertFalse(any(a.block(.75)))

    def test_warm_lift_and_room(self):
        a=Synth()
        a.instrument.sparkle(True)
        notes=list(a.instrument.notes)
        self.assertTrue(notes[0][0]<notes[1][0]<notes[2][0])
        self.assertTrue(any(a.block(.8)))
        for _ in range(18):
            a.block(.8)
        tail=array('h',a.block(.8))
        self.assertTrue(any(tail))
        self.assertNotEqual(tail[::2],tail[1::2])
        for _ in range(162):
            a.block(.8)
        self.assertFalse(any(a.block(.8)))

    def test_swell_and_descent(self):
        a=Synth()
        a.change(20)
        self.assertTrue(a.instrument.space.voices)
        notes=list(a.instrument.notes)[-4:-1]
        self.assertTrue(notes[0][0]>notes[1][0]>notes[2][0])

    def test_strafe_image(self):
        from score import Ensemble
        for side in (-1,1):
            band=Ensemble()
            band.strafe(72,side)
            left,right=[0.]*2400,[0.]*2400
            band.mix(left,right)
            self.assertEqual(sum(map(abs,left))>sum(map(abs,right)),side<0)

    def test_sustained_background(self):
        from score import Atmosphere
        bed=Atmosphere()
        silence=bytes(480*4)
        self.assertEqual(bed.mix(silence,1,False),silence)
        bed.touch(1,1)
        for _ in range(100):
            pcm=bed.mix(silence,.75,False)
        self.assertTrue(any(pcm))
        self.assertEqual(bed.mix(silence,0,False),silence)
        before=bed.level
        bed.mix(silence,.75,True)
        self.assertLess(bed.level,before)
        for _ in range(150):
            pcm=bed.mix(silence,.75,False)
        self.assertEqual(pcm,silence)

    def test_themes_across_sets(self):
        from harmony import Session,THEMES
        import random
        session=Session(random.Random(17))
        player=Instrument()
        entries=[]
        for i in range(15):
            t=3*i
            session.touch(player,t)
            entries.append((session.theme,player.cursor,player.step))
            player.gesture((-1,True,0))
            session.touch(player,t+.5,landing=True)
            self.assertEqual(player.cursor,entries[-1][1]+1)
        self.assertEqual(len({v[0] for v in entries[:12]}),4)
        for i in range(0,15,3):
            group=entries[i:i+3]
            self.assertEqual(len({v[0] for v in group}),1)
            self.assertEqual(len({v[1] for v in group}),3)
            self.assertEqual(len({v[2] for v in group}),3)
            if i:
                self.assertNotEqual(entries[i-1][0],entries[i][0])
        self.assertEqual(len(set(THEMES)),4)

    def test_hall_decay_and_echo(self):
        from harmony import Space,RATE
        room=Space()
        room.remaining=int(3.6*RATE)
        samples=list(room.render([1.]+[0.]*room.remaining))
        self.assertGreater(samples[4860][0],.09)
        self.assertGreater(samples[7290][1],.08)
        def energy(start):
            return sum(l*l+r*r for l,r in samples[start:start+4800])
        self.assertGreater(energy(36000),1e-7)
        self.assertLess(energy(72000),energy(36000))
        self.assertEqual(samples[-1],(0.,0.))

    def test_string_phrase_continues_across_inputs(self):
        from score import Atmosphere
        bed=Atmosphere()
        for i in range(60):
            bed.touch(1,1)
            bed.mix(bytes(480*4),.75,False)
        self.assertGreater(bed.cursor,2)
        self.assertGreater(len(bed.voices),3)
        a=Instrument()
        a.sparkle(True)
        self.assertLess(max(n[0] for n in a.notes)*24000/4096,440)

    def test_backing_tracks_lead_and_ducks(self):
        from score import Atmosphere
        pitches=[]
        for key in (50,65):
            bed=Atmosphere()
            bed.level=1.
            bed.touch(1,2,key)
            bed.mix(bytes(480*4),1,False)
            self.assertLess(bed.level,.85)
            self.assertEqual({v[-1] for v in bed.voices},{0,1,2,3})
            pitches.append(bed.voices[0][0])
        self.assertGreater(pitches[1],pitches[0])
