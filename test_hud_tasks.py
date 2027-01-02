import io
import queue
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import Mock,patch

import hud_tasks
from test_goldsrc import header,frame

class Tasks(unittest.TestCase):
    def test_demo_process_and_focus_epoch(self):
        with tempfile.TemporaryDirectory() as folder:
            task=hud_tasks.DemoTask()
            try:
                task.resumed=0
                path=Path(folder,'gc_test.dem')
                path.write_bytes(header()+frame(.1,275))
                self.assertIsNone(task.tick(folder,1,0))
                self.assertTrue(task.busy)
                task.pause()
                task.resumed=0
                limit=time.monotonic()+6
                while time.monotonic()<limit:
                    done=task.tick(folder,1,0)
                    if done is not None:
                        break
                    time.sleep(.005)
                self.assertIsNotNone(done)
                self.assertEqual(task.path,path)
                self.assertFalse(task.busy)
                self.assertEqual(task.parser.map_name,'flat')
                # A late result from the previous focus session must be discarded.
                self.assertIsNone(task.tick(folder,1,2))
                with path.open('ab') as f:
                    f.write(frame(.2,310))
                limit=time.monotonic()+5
                while time.monotonic()<limit:
                    if task.tick(folder,2,2) and task.report:
                        break
                    time.sleep(.005)
                self.assertEqual(task.report['last_speed'],310)
            finally:
                task.close()
            self.assertFalse(task.worker.is_alive())

    def test_log_order(self):
        dest=io.StringIO()
        with redirect_stdout(dest):
            log=hud_tasks.LogTask()
            for i in range(4):
                log.rows.put_nowait(dict(i=i))
            log.close()
        self.assertEqual(dest.getvalue().splitlines(),['HUD:{"i":%d}'%i for i in range(4)])

    def test_audio_discards_stale_and_muted_cues(self):
        events=queue.Queue()
        epoch=Mock(value=2)
        now=time.monotonic()
        for tag,at in [(1,now),(2,now-2),(2,now)]:
            events.put((tag,at,'play',(None,.75)))
        events.put(None)
        with patch('hud_tasks.mp.parent_process',return_value=Mock()),patch('evolving.Audio') as audio:
            hud_tasks._audio(events,epoch)
            audio.return_value.play.assert_called_once_with(None,.75)
            audio.return_value.close.assert_called_once()

    def test_audio_never_waits_on_full_queue(self):
        task=hud_tasks.AudioTask.__new__(hud_tasks.AudioTask)
        task.commands=queue.Queue(1)
        task.epoch=Mock(value=0)
        task.play(None,1)
        task.gesture(1,1)
        task.mute()
        self.assertEqual(task.epoch.value,1)
        self.assertEqual(task.commands.qsize(),1)
