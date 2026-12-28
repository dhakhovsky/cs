import http.client
import tempfile
from pathlib import Path
from session_log import Recorder
import json
import unittest
from unittest.mock import patch
from voice_bridge import Bridge, sample, negotiate

class BridgeTests(unittest.TestCase):
    def test_telemetry(self):
        packet=sample([(10,['A'], -6, 2,120),(58,['D'],8,0,0)],
                      [(25,320,b'abc')],'up',(),1000)
        self.assertEqual(packet['attempt_ms'],[1010])
        self.assertEqual(packet['paired_samples'],2)
        self.assertEqual(packet['frame_ms'],1025)
        self.assertEqual(packet['controls'],[[1010,'D',2,2,120]])
        self.assertEqual(packet['jpeg'],'YWJj')

    @patch('voice_bridge.urllib.request.urlopen')
    def test_session(self,api):
        api.return_value.__enter__.return_value.read.return_value=b'answer'
        self.assertEqual(negotiate(b'v=0','test-secret'),b'answer')
        request=api.call_args.args[0]
        self.assertEqual(request.get_header('Authorization'),'Bearer test-secret')
        self.assertNotIn(b'test-secret',request.data)
        self.assertIn(b'name="sdp"',request.data)
        self.assertIn(b'watch_attempts',request.data)
        self.assertIn(b'"create_response": false',request.data)

    @patch('voice_bridge.negotiate',return_value=b'answer')
    def test_origin_and_stream(self,call):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        bridge=Bridge(Recorder(Path(tmp.name)))
        self.addCleanup(bridge.close)
        def request(path,origin,token):
            con=http.client.HTTPConnection('127.0.0.1',bridge.http.server_port,timeout=3)
            self.addCleanup(con.close)
            con.request('POST',path,b'{"key":"test","sdp":"offer"}',{'Origin':origin,'X-Copilot':token})
            r=con.getresponse()
            self.addCleanup(r.close)
            return r
        self.assertEqual(request('/session','https://example.org',bridge.token).status,403)
        self.assertEqual(request('/feed',bridge.origin,'wrong').status,403)
        call.assert_not_called()
        self.assertEqual(request('/session',bridge.origin,bridge.token).read(),b'answer')
        call.assert_called_once_with(b'offer','test')
        r=request('/feed',bridge.origin,bridge.token)
        self.assertFalse(json.loads(r.readline())['active'])
        bridge.publish(True,{'samples':5})
        self.assertEqual(json.loads(r.readline())['sample'],{'samples':5})
        bridge.publish(False)
        self.assertFalse(json.loads(r.readline())['active'])
