import json
from http.client import HTTPConnection
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from ocean_sim.review import Hints

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from watch_video import analyze, server


def track(state, box=(20,20,40,40), ident=1):
    return {'id':ident,'box':box,'state':state}


class HintTests(unittest.TestCase):
    def test_loss_threshold_deduplication_and_recovery(self):
        hints = Hints([0,0,100,100],1)
        self.assertEqual(hints.step(0,[track('confirmed')]),[])
        self.assertEqual(hints.step(.7,[track('lost')]),[])
        event, = hints.step(1,[track('lost')])
        self.assertEqual((event['missing_s'],event['last_seen_s']),(1,0))
        self.assertEqual(hints.step(1.5,[track('lost')]),[])
        hints.step(1.7,[track('confirmed')])
        self.assertEqual(event['reacquired_s'],1.7)
        self.assertEqual(len(hints.step(2.8,[track('lost')])),1)

    def test_never_alert_from_unconfirmed_track_or_zone_edge(self):
        hints = Hints([0,0,100,100],1)
        hints.step(0,[track('confirmed',(0,20,6,40))])
        hints.step(2,[track('lost'),track('lost',ident=2)])
        self.assertFalse(hints.events)

    def test_invalid_time(self):
        hints = Hints([0,0,100,100],1)
        hints.step(0,[])
        for bad in (0,-1,float('nan')):
            with self.assertRaises(ValueError):
                hints.step(bad,[])


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'ffmpeg/ffprobe required')
class ReviewIntegrationTests(unittest.TestCase):
    def test_video_to_ui_and_action_log(self):
        import importlib.util
        if importlib.util.find_spec('numpy') is None:
            self.skipTest('numpy required for detector input')
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root/'camera.mp4'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=c=blue:s=80x48:r=8:d=2','-c:v','libx264','-threads','1',str(video)],check=True)
            calls = []

            def detect(frame):
                calls.append(frame.shape)
                return [[12,10,25,24,.9]] if len(calls) <= 4 else []

            output = root/'out'
            data = analyze(video,output,detect,zone=[0,.25,1,1],missing_seconds=.5)
            self.assertEqual(data['status'],'complete')
            self.assertEqual(calls,[(36,80,3)]*16)
            event, = data['events']
            self.assertEqual(event['last_seen_s'],.375)
            self.assertEqual(event['raised_s'],.875)
            self.assertEqual(event['box'],[12,22,25,36])
            with server(output,0) as http:
                worker = Thread(target=http.serve_forever,daemon=True)
                worker.start()
                conn = HTTPConnection('127.0.0.1',http.server_port,timeout=4)
                own = f'http://127.0.0.1:{http.server_port}'
                try:
                    def request(path, method='GET', body=None, headers=None):
                        conn.request(method,path,body,headers or {})
                        response = conn.getresponse()
                        return response.status,response.read()

                    self.assertEqual(request('/')[0],200)
                    code, css = request('/ui/tokens.css')
                    self.assertEqual((code,css[:2]),(200,b'/*'))
                    self.assertEqual(request('/ui/../pyproject.toml')[0],404)
                    code, page = request('/pipeline.html')
                    self.assertEqual((code,b'ui/tokens.css' in page),(200,True))
                    code, chunk = request('/video',headers={'Range':'bytes=0-23'})
                    self.assertEqual((code,len(chunk)),(206,24))
                    code,jpeg = request('/snapshot/1')
                    self.assertEqual(code,200)
                    self.assertTrue(jpeg.startswith(b'\xff\xd8'))
                    self.assertEqual(request('/api/review',headers={'Host':'unrelated.test'})[0],403)
                    self.assertEqual(request('/api/actions','POST','{}')[0],403)
                    payload = json.dumps({'event_id':1,'action':'seen'})
                    headers = {'Origin':own,'Content-Type':'application/json'}
                    for _ in range(2):
                        self.assertEqual(request('/api/actions','POST',payload,headers)[0],200)
                    self.assertEqual(len(json.loads((output/'actions.json').read_text())),1)
                    self.assertEqual(json.loads(request('/api/review')[1])['actions'][0]['action'],'seen')
                    video.unlink()
                    status = json.loads(request('/api/review')[1])
                    self.assertEqual((status['status'],status['events']),('input_error',[]))
                    self.assertEqual(request('/video')[0],404)
                finally:
                    conn.close()
                    http.shutdown()
                    worker.join()

    def test_corrupt_video_is_not_a_person_hint(self):
        import importlib.util
        if importlib.util.find_spec('numpy') is None:
            self.skipTest('numpy required for detector input')
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root/'broken.mp4'
            video.write_bytes(b'not a video')
            data = analyze(video,root/'result',lambda _:self.fail('detector was called'),zone=[0,0,1,1],missing_seconds=1)
            self.assertEqual((data['status'],data['frames'],data['events']),('input_error',[],[]))
