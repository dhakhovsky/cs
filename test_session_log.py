import json
import tempfile
import struct
from pathlib import Path
import unittest
from unittest.mock import patch
import goldsrc
from test_goldsrc import frame, header
from session_log import Recorder,link

class Recording(unittest.TestCase):
    def test_timeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            d=root/'gc_run.dem'
            data=bytearray(header()+frame(.1)+frame(.15))
            struct.pack_into('<I',data,540,len(data))
            struct.pack_into('<3f',data,544+9+104,11,22,33)
            d.write_bytes(data+bytes(4))
            with d.open('rb') as f:
                a,b=goldsrc.Demo().read(f)
            r=Recorder(root)
            self.assertFalse(r.speech('You','before recording'))
            r.wall+=5  # Fixture file predates this artificial session clock.
            r.start('up')
            r.toggle(True)
            with patch.object(r,'ms',return_value=1000):
                r.write('input',keys=['A'],dx=-1,dy=0,wheel=120)
                r.mark('q')
                r.position(d,a)
            with patch.object(r,'ms',return_value=1050):
                r.position(d,b)
            with patch.object(r,'ms',return_value=2000):
                r.speech('You','What is sync?','q')
                r.speech('Copilot','Check direction agreement.','a')
            r.toggle(False)
            r.position(d,b)
            r.close()
            result=link(r.folder,d)
            events=[json.loads(row) for row in result.read_text().splitlines()]
            question=next(e for e in events if e.get('speaker')=='You')
            self.assertEqual(question['xyz'],[11,22,33])
            self.assertEqual(question['estimated_demo_ms'],100)
            self.assertEqual(question['ms'],2000)
            self.assertEqual(sum(e['kind']=='position' for e in map(json.loads,(r.folder/'timeline.jsonl').read_text().splitlines())),2)
            self.assertIn('Copilot: Check',(r.folder/'transcript.txt').read_text())
            self.assertEqual(d.read_bytes(),data+bytes(4))
    def test_unfinished(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)/'gc_temp.dem'
            d.write_bytes(header()+frame(.1))
            with self.assertRaisesRegex(ValueError,'stop'):
                link(Path(tmp),d)

    def test_cap_in_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            d=root/'gc_jump.dem'
            data=bytearray(header()+frame(.1,310,0,0)+frame(.11,240,-1,260,2))
            struct.pack_into('<I',data,540,len(data))
            d.write_bytes(data+bytes(4))
            with d.open('rb') as f:
                a,b=goldsrc.Demo().read(f)
            r=Recorder(root)
            r.wall+=5
            r.start('up')
            r.toggle(True)
            with patch.object(r,'ms',return_value=1000):
                r.position(d,a)
                r.speech('You','Why the drop?')
            r.close()
            with patch.dict('os.environ',CS_PLAYER_MAXSPEED='250'):
                out=link(r.folder,d)
            review=(r.folder/'gc_jump.review.txt').read_text()
            self.assertIn('Why the drop?',review)
            self.assertIn('loss 70',review)
            self.assertIn('possible_jump_cap',out.read_text())
