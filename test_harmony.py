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
        for _ in range(232):a.block(.75)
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
        for _ in range(212):
            a.block(.8)
        self.assertFalse(any(a.block(.8)))

    def test_swell_and_descent(self):
        a=Synth()
        a.change(20)
        self.assertTrue(a.instrument.space.voices)
        notes=list(a.instrument.notes)[-3:]
        self.assertTrue(notes[0][0]>notes[1][0]>notes[2][0])

    def test_strafe_image(self):
        from score import Ensemble
        for side in (-1,1):
            band=Ensemble()
            band.strafe(72,side)
            left,right=[0.]*2400,[0.]*2400
            band.mix(left,right)
            self.assertEqual(sum(map(abs,left))>sum(map(abs,right)),side<0)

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

    def test_unison_echo_preserves_notes_and_intervals(self):
        from harmony import RATE,PARTS
        player=Instrument()
        player.melody=(69,69,77,72)
        for i,frames in enumerate((960,4320,1440,0)):
            player.gesture((1,True,i))
            player.space.render([0.]*frames)
        self.assertEqual([n for _,n,_ in player.space.voices],[57,57,65,60])
        self.assertEqual([p for p,_,_ in player.space.voices],[6720,5760,1440,0])
        self.assertTrue(all(delay>0 for delay,*_ in PARTS))
        player.space.render([0.]*(2*RATE))
        self.assertFalse(player.space.voices)

    def test_lift_and_landing_echo_the_exact_lead(self):
        from harmony import RATE,SIZE
        for lift in (False,True):
            player=Instrument()
            player.sparkle(lift)
            for primary,echo in zip(player.notes,player.space.voices):
                pos,note,gain=echo
                self.assertAlmostEqual(primary[0]*RATE/SIZE,440*2**((note-69)/12))
                self.assertEqual(primary[3],pos)
                self.assertLess(gain,primary[1])

    def test_no_independent_notes(self):
        player=Instrument()
        player.gesture((-1,False,0))
        self.assertFalse(player.space.voices)
        for _ in range(100):
            self.assertFalse(any(l or r for l,r in player.space.render([0.]*480)))

    def test_pad_only_sustains_triggered_notes(self):
        from harmony import TrancePad,RATE
        pad=TrancePad()
        def block(n):
            left,right=[0.]*n,[0.]*n
            pad.mix(left,right)
            return left
        self.assertFalse(any(block(480)))
        pad.enter((53,57,60),.54)
        self.assertFalse(any(block(2400)))
        block(RATE)
        self.assertTrue(any(block(480)))
        pad.enter((60,57,53),.5)
        block(RATE)
        self.assertEqual([p[0] for p in pad.parts],[60,57,53])
        block(3*RATE)
        self.assertFalse(any(block(480)))

    def test_launch_builds_only_on_net_gain(self):
        from harmony import bounce
        a=Synth()
        energy=lambda clip: sum(x*x for x in clip)
        levels=[energy(bounce(True,i)) for i in range(6)]
        self.assertTrue(all(x<y for x,y in zip(levels,levels[1:])))
        for stage in range(1,8):
            a.change(8,4)
            a.instrument.sparkle(True)
            self.assertIs(a.instrument.impacts[-1][0],bounce(True,min(stage,5)))
        a.change(8,-2)
        self.assertIs(a.instrument.impacts[-1][0],bounce(False,0))
        a.instrument.sparkle(True)
        self.assertIs(a.instrument.impacts[-1][0],bounce(True,0))
