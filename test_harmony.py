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
        from harmony import THEMES,voicing
        for theme in THEMES:
            for step,n in enumerate(theme):
                self.assertIn(n%12,[p%12 for p in voicing(step)[1:4]])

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
        self.assertEqual(list(a.instrument.space.voices),[(0,69)])
        self.assertTrue(any(a.block(.8)))
        for _ in range(18):
            a.block(.8)
        tail=array('h',a.block(.8))
        self.assertTrue(any(tail))
        self.assertNotEqual(tail[::2],tail[1::2])
        for _ in range(212):
            a.block(.8)
        self.assertFalse(any(a.block(.8)))

    def test_landing_has_impact_without_new_lead(self):
        a=Synth()
        a.change(20)
        self.assertFalse(a.instrument.space.voices)
        self.assertTrue(any(a.block(.8)))

    def test_stereo_lead(self):
        from harmony import lead
        left,right=lead(69)
        mid=sum((l+r)**2 for l,r in zip(left,right))
        side=sum((l-r)**2 for l,r in zip(left,right))
        self.assertGreater(side,.1*mid)
        self.assertGreater(mid,side)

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
            player.sparkle(True)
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
        self.assertGreater(samples[4860][0],.045)
        self.assertGreater(samples[7290][1],.045)
        def energy(start):
            return sum(l*l+r*r for l,r in samples[start:start+4800])
        self.assertGreater(energy(36000),1e-7)
        self.assertLess(energy(72000),energy(36000))
        self.assertEqual(samples[-1],(0.,0.))

    def test_only_takeoffs_advance_the_phrase(self):
        from harmony import PHRASE
        for turns in (0,1,7):
            player=Instrument()
            for i,n in enumerate(PHRASE*2):
                player.sparkle(True)
                from score import brighten
                expected=brighten(n) if i>=3 else n
                self.assertEqual(player.space.voices[-1],(0,expected))
                before=list(player.space.voices)
                for j in range(turns):
                    player.gesture(((-1)**j,j%3!=0,j))
                player.landing(10)
                player.sparkle(False,10)
                self.assertEqual(before,list(player.space.voices))
                self.assertEqual(player.cursor,(i+1)%len(PHRASE))
                player.space.render([0.]*480)
            player.space.render([0.]*24000)
            self.assertFalse(player.space.voices)

    def test_strafe_alone_is_silent(self):
        player=Instrument()
        for match in (False,True):
            player.gesture((-1,match,0))
            self.assertFalse(any(player.block(480)))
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
        from harmony import launch,landing_hit
        a=Synth()
        energy=lambda clip: sum(x*x for x in clip)
        levels=[energy(launch(i)[0]) for i in range(6)]
        self.assertTrue(all(x<y for x,y in zip(levels,levels[1:])))
        for stage in range(1,8):
            a.change(8,4)
            a.instrument.sparkle(True)
            self.assertIs(a.instrument.space.launches[-1][0],launch(min(stage,5)))
        a.change(8,-2)
        self.assertIs(a.instrument.impacts[-1][0],landing_hit(0))
        a.instrument.sparkle(True)
        self.assertIs(a.instrument.space.launches[-1][0],launch(0))

    def test_launch_bypasses_room(self):
        from harmony import Space,launch,RATE
        room=Space()
        room.remaining=RATE
        room.launches.append((launch(5),0))
        samples=list(room.render([0.]*RATE))
        end=len(launch(5)[0])
        self.assertTrue(any(l!=r for l,r in samples[:end]))
        self.assertFalse(any(l or r for l,r in samples[end:]))

    def test_every_major_phrase_uses_the_chord(self):
        from score import brighten,chord
        from harmony import THEMES
        for theme in THEMES:
            for i,pitch in enumerate(theme):
                notes=chord(i,True)
                self.assertIn(brighten(pitch)%12,[n%12 for n in notes[1:4]])
                self.assertTrue(all(n%12 in (2,4,6,7,9,11,1) for n in notes))

    def test_streak_arrangement_and_reset(self):
        a=Synth()
        for gains in range(9):
            player=a.instrument
            player.space.band.voices.clear()
            player.sparkle(True)
            self.assertEqual(player.major,gains>=3)
            self.assertEqual(len(player.space.band.voices),2 if gains>=5 else 0)
            self.assertEqual(bool(player.space.band.drums),gains>=7)
            a.change(10,10)
        a.change(12,-2)
        player.space.band.voices.clear()
        player.sparkle(True)
        self.assertFalse(player.major)
        self.assertFalse(player.space.band.voices)
        self.assertFalse(any(pos<0 for _,pos,_,_ in player.space.band.drums))
