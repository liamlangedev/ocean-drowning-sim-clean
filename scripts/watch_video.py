"""Analyze a local camera MP4 and serve its human-review console. No simulator inputs."""
import argparse
from datetime import datetime, timezone
from functools import partial
from http.server import ThreadingHTTPServer
from io import BytesIO
import json
from math import ceil, isfinite
from pathlib import Path
import subprocess
import sys
from threading import Lock
from urllib.parse import urlsplit

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from ocean_sim.config import dump
from ocean_sim.dashboard import Handler
from ocean_sim.episode import sha256
from ocean_sim.review import Hints
from ocean_sim.track import Tracker
from ocean_sim.ui import asset, pipeline_page


def probe(video):
    result = subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_frames','-show_streams',
                             '-show_entries','frame=best_effort_timestamp_time,width,height:stream=width,height,codec_name:stream_side_data=rotation',
                             '-of','json',str(video)], capture_output=True, text=True)
    if result.returncode or result.stderr.strip():
        raise ValueError('MP4 konnte nicht vollständig gelesen werden')
    data = json.loads(result.stdout)
    stream = next(iter(data.get('streams', [])), None)
    times = [float(row['best_effort_timestamp_time']) for row in data.get('frames', [])]
    if not stream or len(times) < 2 or any(not isfinite(t) for t in times) or any(a >= b for a,b in zip(times,times[1:])):
        raise ValueError('MP4 benötigt mindestens zwei Frames mit aufsteigenden Zeitstempeln')
    if stream.get('codec_name') != 'h264' or any(item.get('rotation',0) for item in stream.get('side_data_list', [])):
        raise ValueError('Für dieses Replay bitte eine ungedrehte H.264-MP4 verwenden')
    size = stream['width'], stream['height']
    if any((f['width'],f['height']) != size for f in data['frames']):
        raise ValueError('Das Bildformat ändert sich innerhalb der Aufnahme')
    if any(b-a > 1 for a,b in zip(times,times[1:])):
        raise ValueError('Zeitlücke von über einer Sekunde in der Aufnahme')
    return *size, [t-times[0] for t in times]


def decoder(video):
    return subprocess.Popen(['ffmpeg','-nostdin','-v','error','-xerror','-threads','1','-noautorotate','-i',str(video),
                             '-map','0:v:0','-fps_mode','passthrough','-an','-f','rawvideo','-pix_fmt','bgr24','-threads','1','-'],
                            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)


def analyze(video, output, detect, *, zone, missing_seconds, synthetic=False, model=None):
    """A read failure is terminal, never represented as frames with no detections."""
    video, output = video.resolve(), output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    stat = video.stat()
    source = {'path':str(video),'size':stat.st_size,'mtime_ns':stat.st_mtime_ns,'sha256':sha256(video)}
    dump(output/'source.json',source)
    data = {'source':video.name,'mode':'MP4-Replay','status':'input_error','frames':[],'events':[], 'zone':zone,
            'source_sha256':source['sha256'], 'hint_after_s':missing_seconds, 'synthetic':synthetic,
            'detector':model, 'detail':'Auswertung nicht abgeschlossen'}
    dump(output/'review.json',data)
    try:
        import numpy as np
        w,h,times = probe(video)
        data.update(size=[w,h],duration_s=round(times[-1],6))
        x0,y0,x1,y1 = map(int,(zone[0]*w,zone[1]*h,zone[2]*w,zone[3]*h))
        if x1-x0 < 2 or y1-y0 < 2:
            raise ValueError('Wasserbereich ist zu klein')
        # Time is measured from video timestamps, not the tracker's frame count.
        min_dt = min(b-a for a,b in zip(times,times[1:]))
        tracker = Tracker(high=.15,low=.1,min_hits=3,max_lost=ceil((missing_seconds+2)/min_dt))
        hints = Hints([x0,y0,x1,y1],missing_seconds)
        with decoder(video) as process:
            try:
                for i,t in enumerate(times):
                    raw = process.stdout.read(w*h*3)
                    if len(raw) != w*h*3:
                        raise ValueError(f'Videodaten fehlen ab Bild {i+1}')
                    pixels = np.frombuffer(raw,np.uint8).reshape(h,w,3)
                    try:
                        detections = detect(pixels[y0:y1,x0:x1])
                    except Exception as exc:
                        raise ValueError(f'Detektorfehler bei Bild {i+1}') from exc
                    boxes = [[a+x0,b+y0,c+x0,d+y0,s] for a,b,c,d,s in detections]
                    tracks = tracker.step(i,boxes)
                    hints.step(t,tracks)
                    data['frames'].append({'t':round(t,6),'tracks':tracks,'detections':len(boxes)})
                if process.stdout.read(1) or process.wait() != 0:
                    raise ValueError('Dekodierung fehlgeschlagen oder Bildanzahl stimmt nicht')
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
        stat = video.stat()
        if (stat.st_size,stat.st_mtime_ns) != (source['size'],source['mtime_ns']) or sha256(video) != source['sha256']:
            raise ValueError('Die Quelldatei wurde während des Laufs verändert')
        data.update(status='complete',detail='Aufzeichnung vollständig ausgewertet',events=hints.events)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        data.update(detail=str(exc),frames=[],events=[])
    dump(output/'review.json',data)
    return data


class ReviewState:
    def __init__(self, output):
        self.output = output
        self.data = json.loads((output/'review.json').read_text())
        self.source = json.loads((output/'source.json').read_text())
        self.video = Path(self.source['path'])
        self.events = {event['id']:event for event in self.data['events']}
        self.actions = output/'actions.json'
        self.lock = Lock()
        self.log = json.loads(self.actions.read_text()) if self.actions.is_file() else []

    def available(self):
        try:
            stat = self.video.stat()
            return stat.st_size == self.source['size'] and stat.st_mtime_ns == self.source['mtime_ns']
        except OSError:
            return False

    def status(self):
        if not self.available():
            return {'status':'input_error','detail':'Quelldatei fehlt oder wurde verändert'}
        return {key:self.data[key] for key in ('status','detail')}

    def payload(self):
        with self.lock:
            data = {**self.data,'actions':list(self.log),**self.status()}
        if data['status'] != 'complete':
            data.update(events=[],frames=[])
        return data

    def mark(self, ident, action):
        if type(ident) is not int or ident not in self.events or action not in ('seen','dismissed'):
            raise ValueError('Unbekannter Hinweis oder Aktion')
        if not self.available() or self.data['status'] != 'complete':
            raise ValueError('Aufnahme nicht verfügbar')
        with self.lock:
            prior = next((entry for entry in self.log if entry['event_id']==ident),None)
            if prior:
                if prior['action'] != action:
                    raise ValueError('Dieser Hinweis wurde bereits bearbeitet')
                return prior
            entry = {'event_id':ident,'track_id':self.events[ident]['track_id'],'action':action,
                     'at':datetime.now(timezone.utc).isoformat()}
            dump(self.actions,[*self.log,entry])
            self.log.append(entry)
            return entry

    def thumbnail(self, ident):
        event = self.events[ident]
        result = subprocess.check_output(['ffmpeg','-nostdin','-v','error','-threads','1','-noautorotate',
                                          '-ss',str(event['last_seen_s']),'-i',str(self.video),'-frames:v','1','-threads','1',
                                          '-f','image2pipe','-vcodec','png','-'], timeout=12,stderr=subprocess.DEVNULL)
        with Image.open(BytesIO(result)) as image:
            a,b,c,d = event['box']
            pad = max(16,(c-a)*.8,(d-b)*.8)
            crop = image.convert('RGB').crop((max(0,int(a-pad)),max(0,int(b-pad)),min(image.width,ceil(c+pad)),min(image.height,ceil(d+pad))))
            crop.thumbnail((320,180))
            jpeg = BytesIO()
            crop.save(jpeg,format='JPEG',quality=85)
        return jpeg.getvalue()


class ReviewHandler(Handler):
    def local_host(self):
        port = self.server.server_port
        return self.headers.get('Host') in {f'127.0.0.1:{port}',f'localhost:{port}'}

    def route(self,head):
        if not self.local_host():
            self.send_data({'error':'Nur lokal verfügbar'},head,status=403)
            return
        path = urlsplit(self.path).path
        state = self.library
        try:
            if path == '/api/review':
                self.send_data(state.payload(),head)
            elif path == '/api/status':
                self.send_data(state.status(),head)
            elif path == '/video' and state.available() and state.data['status']=='complete':
                self.video(state.video,head)
            elif path.startswith('/snapshot/') and state.available():
                self.send_data(state.thumbnail(int(path.removeprefix('/snapshot/'))),head,'image/jpeg')
            elif path in ('/','/review.js','/review.css'):
                names = {'/':('index.html','text/html'),'/review.js':('review.js','text/javascript'),'/review.css':('review.css','text/css')}
                file,mime = names[path]
                self.send_data((ROOT/'src/ocean_sim/review_web'/file).read_bytes(),head,mime+'; charset=utf-8')
            elif path.startswith('/ui/'):
                data,mime = asset(path.removeprefix('/ui/'))
                self.send_data(data,head,mime)
            elif path == '/pipeline.html':
                data,mime = pipeline_page()
                self.send_data(data,head,mime)
            else:
                self.send_data({'error':'Nicht verfügbar'},head,status=404)
        except (BrokenPipeError,ConnectionResetError):
            return
        except (OSError,ValueError,KeyError,subprocess.SubprocessError):
            self.send_data({'error':'Nicht verfügbar'},head,status=404)

    def do_POST(self):
        host = self.headers.get('Host')
        if self.path != '/api/actions' or not self.local_host() or self.headers.get('Origin') != f'http://{host}':
            self.send_data({'error':'Nicht erlaubt'},False,status=403)
            return
        try:
            size = int(self.headers.get('Content-Length','0'))
            if not 0 < size <= 1024 or self.headers.get_content_type() != 'application/json':
                raise ValueError('Ungültige Anfrage')
            payload = json.loads(self.rfile.read(size))
            self.send_data(self.library.mark(payload['event_id'],payload['action']),False)
        except (ValueError,KeyError,TypeError) as exc:
            self.send_data({'error':str(exc)},False,status=400)
        except OSError:
            self.send_data({'error':'Lokales Protokoll nicht verfügbar'},False,status=500)


def server(output,port):
    return ThreadingHTTPServer(('127.0.0.1',port),partial(ReviewHandler,library=ReviewState(output)))


def zone_type(text):
    try:
        a,b,c,d = map(float,text.split(','))
        if 0 <= a < c <= 1 and 0 <= b < d <= 1:
            return [a,b,c,d]
    except ValueError:
        pass
    raise argparse.ArgumentTypeError('Normierter Wasserbereich x0,y0,x1,y1 zwischen 0 und 1 erforderlich')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    run = sub.add_parser('analyze')
    run.add_argument('video',type=Path)
    run.add_argument('--output',type=Path,required=True)
    run.add_argument('--weights',type=Path,default=ROOT/'outputs/models/yolox.onnx')
    run.add_argument('--zone',type=zone_type,required=True,help='Wasserbereich als normierte x0,y0,x1,y1; 0,0,1,1 für Wasserband')
    run.add_argument('--missing-seconds',type=float,default=4)
    run.add_argument('--synthetic',action='store_true',help='Aufnahme deutlich als Simulation kennzeichnen')
    run.add_argument('--serve',action='store_true',help='Lokale Konsole direkt nach der Auswertung starten')
    run.add_argument('--port',type=int,default=8093)
    serve = sub.add_parser('serve')
    serve.add_argument('output',type=Path)
    serve.add_argument('--port',type=int,default=8093)
    args = parser.parse_args()
    try:
        if args.command == 'analyze':
            if not args.video.is_file() or args.video.suffix.lower() != '.mp4':
                parser.error('Lokale MP4-Datei erforderlich')
            if not isfinite(args.missing_seconds) or args.missing_seconds <= 0:
                parser.error('--missing-seconds muss positiv und endlich sein')
            from station_yolo import MODEL_SHA, PersonDetector, THRESHOLD, cv2
            cv2.setNumThreads(1)
            model = PersonDetector(args.weights)
            data = analyze(args.video,args.output,lambda frame:model(frame,THRESHOLD),zone=args.zone,
                           missing_seconds=args.missing_seconds, synthetic=args.synthetic,
                           model={'name':'YOLOX-S COCO','weights_sha256':MODEL_SHA,'threshold':THRESHOLD})
            print(f"{data['detail']} · {len(data['frames'])} Bilder · {len(data['events'])} Hinweise")
            if not args.serve:
                return 0 if data['status']=='complete' else 1
        with server(args.output,args.port) as http:
            print(f'http://127.0.0.1:{http.server_port}',flush=True)
            http.serve_forever()
    except KeyboardInterrupt:
        return 0
    except (OSError,ValueError,ImportError) as exc:
        parser.exit(1,f'{exc}\n')


if __name__ == '__main__':
    sys.exit(main())
