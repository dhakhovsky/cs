import unittest
import struct
from unittest.mock import patch
import game_copilot as c

class Practice(unittest.TestCase):
    def setUp(self):
        self.buf = bytearray(c.MB+c.SLOT)
        self.read = lambda off,n: bytes(self.buf[off:off+n])
        struct.pack_into('<iiqi',self.buf,0,1,3,100,4)
        self.buf[64:68]=b'\xff\xd8\xff\xd9'

    def test_capture(self):
        self.assertEqual(c.frame(self.read,101),(100,self.read(64,4)))
        self.assertIsNone(c.frame(self.read,6000000))
        self.assertIsNone(c.frame(lambda a,n: bytes(4) if n==4 and a==4 else self.read(a,n),101))
        struct.pack_into('<i',self.buf,16,c.MB)
        self.assertIsNone(c.frame(self.read,101))

    def test_audio(self):
        struct.pack_into('<i4xqii8xhh',self.buf,c.MB,1,90,4,0,-305,27)
        self.assertEqual(c.peak(self.read,100),305)
        self.buf[c.MB+20]=4
        self.assertIsNone(c.peak(self.read,100))

    def test_raw(self):
        packet=struct.pack('<28xHh4xii8x',1024,-120,-13,2)
        self.assertEqual(c.mouse(packet),(-13,2,-120))
        self.assertEqual(c.mouse(packet[:30]),(0,0,0))

    def test_turns(self):
        rows=[(i*10,['A'],2,0,120 if i==3 else 0) for i in range(30)]
        stats=c.summarize(rows,'up')
        self.assertEqual(stats['attempt_ms'],[30])
        self.assertEqual(c.local(stats),'SKIP')
        self.assertEqual(c.local(c.summarize(rows,'down')),'SKIP')
        self.assertEqual(c.local(c.summarize([(t,k,-x,y,w) for t,k,x,y,w in rows],'up')),'SKIP')

    def test_space(self):
        self.assertEqual(c.summarize([(0,['space'],0,0,0)],'space',['space'])['attempt_ms'],[])
        rows=[(i,['space','D'],3,0,0) for i in range(40)]
        self.assertEqual(c.summarize(rows,'space')['attempt_ms'],[0])

    @patch('game_copilot.urllib.request.urlopen')
    def test_cloud(self,send):
        send.return_value.__enter__.return_value.read.return_value=b'{"output":[{"content":[{"type":"output_text","text":"SKIP"}]}]}'
        body=c.payload({},[],[(10,12,b'jpeg')])
        self.assertFalse(body['store'])
        self.assertTrue(body['input'][0]['content'][1]['image_url'].endswith('anBlZw=='))
        self.assertEqual(c.ask('fake',body),'SKIP')
        self.assertEqual(send.call_count,1)
