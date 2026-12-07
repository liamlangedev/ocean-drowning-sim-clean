"""Local, read-only replay API with MP4 byte ranges; no model training required."""
import argparse
from collections import defaultdict
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from .config import CAMERAS
from .episode import artifact, read_episode
from .ui import asset, pipeline_page

RANGE = re.compile(r'bytes=(\d*)-(\d*)\Z')


def byte_range(header, size):
    if header is None:
        return 0,size-1,200
    match=RANGE.fullmatch(header)
    if not match or size<=0:
        raise ValueError('Ungültiger Byte-Bereich')
    a,b=match.groups()
    if a:
        start=int(a)
        end=min(size-1,int(b)) if b else size-1
    elif b:
        start,end=max(0,size-int(b)),size-1
    else:
        raise ValueError('Leerer Byte-Bereich')
    if not 0 <= start <= end < size:
        raise ValueError('Byte-Bereich außerhalb der Datei')
    return start,end,206


class Library:
    def __init__(self, root, result=None, variant='clean'):
        self.root=Path(root).resolve()
        episodes=self.root/'episodes'
        if (self.root/'episode.json').is_file():
            self.episodes={self.root.name:self.root}
        elif episodes.is_dir():
            self.episodes={p.name:p for p in sorted(episodes.iterdir()) if p.is_dir() and not p.is_symlink() and (p/'episode.json').is_file()}
        else:
            self.episodes={}
        self.scores=defaultdict(list)
        if result is not None:
            data=json.loads(Path(result).read_text(encoding='utf-8'))
            reports=data.get('reports',{}).get(variant,{})
            if not reports:
                raise ValueError(f'{result}: kein gespeichertes Modellresultat für {variant}')
            for split, metrics in reports.items():
                for record in metrics['predictions']:
                    self.scores[record['episode_id']].append({**record,'split':split})


class Handler(BaseHTTPRequestHandler):
    def __init__(self,*args,library,**kwargs):
        self.library=library
        super().__init__(*args,**kwargs)

    def do_GET(self):
        self.route(False)

    def do_HEAD(self):
        self.route(True)

    def send_data(self,value,head,mime='application/json; charset=utf-8',status=200):
        raw=value if isinstance(value,bytes) else json.dumps(value,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        if not head:
            self.wfile.write(raw)

    def video(self,path,head):
        size=path.stat().st_size
        try:
            start,end,status=byte_range(self.headers.get('Range'),size)
        except ValueError:
            self.send_response(416)
            self.send_header('Content-Range',f'bytes */{size}')
            self.send_header('Content-Length','0')
            self.end_headers()
            return
        count=end-start+1
        self.send_response(status)
        self.send_header('Content-Type','video/mp4')
        self.send_header('Accept-Ranges','bytes')
        self.send_header('Content-Length',str(count))
        if status==206:
            self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
        self.end_headers()
        if not head:
            with path.open('rb') as file:
                file.seek(start)
                while count:
                    block=file.read(min(count,128*1024))
                    if not block:
                        break
                    self.wfile.write(block)
                    count-=len(block)

    def route(self,head):
        path=unquote(urlsplit(self.path).path)
        parts=path.strip('/').split('/')
        try:
            if path in ('/','/app.js','/style.css'):
                names={'/':('index.html','text/html'),'/app.js':('app.js','text/javascript'),'/style.css':('style.css','text/css')}
                filename,mime=names[path]
                self.send_data(files('ocean_sim').joinpath('web',filename).read_bytes(),head,mime+'; charset=utf-8')
            elif path.startswith('/ui/'):
                data,mime=asset(path.removeprefix('/ui/'))
                self.send_data(data,head,mime)
            elif path=='/pipeline.html':
                data,mime=pipeline_page()
                self.send_data(data,head,mime)
            elif path.startswith('/runtime/'):
                relative = path.removeprefix('/runtime/')
                if relative not in {'assist_web/index.html', 'assist_web/app.js'}:
                    raise ValueError('Unknown runtime asset')
                target = Path(__file__).with_name('runtime') / relative
                mime = 'text/html; charset=utf-8' if relative.endswith('.html') else 'text/javascript; charset=utf-8'
                self.send_data(target.read_bytes(), head, mime)
            elif path=='/api/episodes':
                self.send_data({'episodes':list(self.library.episodes)},head)
            elif len(parts) in (4,6) and parts[:2]==['api','episodes']:
                _,_,name,action,*rest=parts
                if name not in self.library.episodes:
                    raise ValueError(f'Keine Episode {name}')
                root=self.library.episodes[name]
                if action=='scores' and not rest:
                    self.send_data({'scores':self.library.scores.get(name,[])},head)
                elif action in ('meta','labels') and not rest:
                    meta,rows=read_episode(root)
                    self.send_data(meta if action=='meta' else {'frames':rows},head)
                elif action=='video' and len(rest)==2 and rest[0] in CAMERAS and rest[1] in ('clean','degraded','overlay'):
                    meta=json.loads(artifact(root,'episode.json').read_text(encoding='utf-8'))
                    self.video(artifact(root,meta['videos'][rest[0]][rest[1]]['path']),head)
                else:
                    raise ValueError('Unbekannte Replay-Route')
            else:
                raise ValueError('Unbekannte Replay-Route')
        except (ValueError,KeyError,FileNotFoundError,TypeError) as exc:
            self.send_data({'error':str(exc)},head,status=404)
        except (BrokenPipeError,ConnectionResetError):
            return


def server(library, port):
    return ThreadingHTTPServer(('127.0.0.1',port),partial(Handler,library=library))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path,default=Path('outputs/demo'),nargs='?')
    p.add_argument('--results',type=Path)
    p.add_argument('--scores-variant',choices=['clean','degraded'],default='clean')
    p.add_argument('--port',type=int,default=8080)
    args=p.parse_args()
    with server(Library(args.root,args.results,args.scores_variant),args.port) as http:
        print(f'http://127.0.0.1:{http.server_port}',flush=True)
        try:
            http.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__=='__main__':
    main()
