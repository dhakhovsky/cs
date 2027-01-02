import subprocess as sp
import tempfile
import unittest
from pathlib import Path
from launch import refresh

class Update(unittest.TestCase):
    def test_update(self):
        with tempfile.TemporaryDirectory() as directory:
            source=Path(directory)/'source'
            client=Path(directory)/'client'
            def git(*args):
                sp.run(['git','-c','user.name=Test','-c','user.email=test@example.org',*args],check=True,stdout=sp.DEVNULL)
            git('init','-b','practice/bhop-coach',source)
            for value in ['first','second']:
                (source/'version').write_text(value)
                git('-C',source,'add','version')
                git('-C',source,'commit','-m',value)
                if value=='first':
                    git('clone',source,client)
            url=sp.check_output(['git','-C',client,'remote','get-url','origin'],text=True).strip()
            refresh(client,url)
            self.assertEqual((client/'version').read_text(),'second')
            refresh(client,url)
            with self.assertRaises(RuntimeError):
                refresh(client,'wrong')
            (client/'version').write_text('mine')
            with self.assertRaises(RuntimeError):
                refresh(client,url)
            self.assertEqual((client/'version').read_text(),'mine')
