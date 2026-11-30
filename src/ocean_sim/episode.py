"""Episode validation, publication, overlays and deterministic sensor variants."""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
from random import Random
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from .config import CAMERAS, digest, dump, load, validate

SCRIPT = Path(__file__).resolve().parents[2]/'scripts/blender_episode.py'
PALETTE = {'swimming':'#61dafb', 'treading_safe':'#91f581', 'active_drowning':'#ffad50', 'passive_drowning':'#ef87eb'}


def artifact(root, relative):
    if not isinstance(relative, str):
        raise ValueError('Artefaktpfad muss Text sein')
    path = (root/relative).resolve()
    if not path.is_relative_to(root.resolve()) or Path(relative).is_absolute():
        raise ValueError(f'Unsicherer Artefaktpfad: {relative}')
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError(f'Artefakt fehlt oder ist leer: {path}')
    return path


def sha256(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def check_video(path, width, height, fps, frames, decode=False):
    result = subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_streams','-of','json',str(path)])
    streams = json.loads(result)['streams']
    if len(streams) != 1:
        raise ValueError(f'{path}: kein Videostream')
    info = streams[0]
    rate = info.get('avg_frame_rate', '0/1').split('/')
    if (info['width'],info['height'],int(info.get('nb_frames', '0'))) != (width,height,frames) or (
            int(rate[1]) == 0 or int(rate[0])/int(rate[1]) != fps):
        raise ValueError(f'{path}: falsche Auflösung, Bildzahl oder FPS')
    if decode:
        subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(path),'-map','0:v:0','-f','null','-'], check=True)


def labels_at(root, meta):
    with artifact(root, meta['labels']).open(encoding='utf-8') as stream:
        return [json.loads(line) for line in stream]


def read_episode(root):
    root = Path(root)
    meta = json.loads(artifact(root, 'episode.json').read_text(encoding='utf-8'))
    return meta, labels_at(root, meta)


def vector(values, size, field):
    if not isinstance(values, list) or len(values) != size or any(type(x) not in (float,int) or not math.isfinite(x) for x in values):
        raise ValueError(f'{field}: {size} endliche Zahlen erwartet')


def check_episode(root, decode=False):
    root = Path(root)
    try:
        meta, rows = read_episode(root)
        cfg = validate(meta['config'])
        if (meta['schema_version'] != 1 or meta['episode_id'] != root.name or
                meta['seed'] != cfg['seed'] or meta['config_sha256'] != digest(cfg)):
            raise ValueError('Episode-ID, Version, Seed oder Konfigurationshash stimmt nicht')
        for k in ('simulator','asset_version','engine','blender'):
            if not isinstance(meta[k], str) or not meta[k]:
                raise ValueError(f'{k} fehlt')
        for key in ('cameras','projection','videos'):
            if set(meta[key]) != set(CAMERAS):
                raise ValueError(f'{key}: Dreikamera-Cluster erforderlich')
        w,h,n,fps = (cfg[k] for k in ('width','height','frames','fps'))
        for name in CAMERAS:
            cam = meta['cameras'][name]
            if cam['size'] != [w,h] or cam['fps'] != fps or cam['shutter'] != 'global_instantaneous':
                raise ValueError(f'{name}: fehlerhafte Kalibrierung oder Synchronität')
            band = cam.get('water_band_xyxy_px',[0,0,w,h])
            vector(band,4,'water_band_xyxy_px')
            if not (0<=band[0]<band[2]<=w and 0<=band[1]<band[3]<=h):
                raise ValueError(f'{name}: Wasserband liegt außerhalb des Bilds')
            for field in ('center','forward','right','up'):
                vector(cam[field],3,field)
            vector(cam['distortion'],5,'distortion')
            if len(cam['intrinsics']) != 3:
                raise ValueError('Intrinsische Matrix muss 3x3 sein')
            for row in cam['intrinsics']:
                vector(row,3,'intrinsics')
            video = meta['videos'][name]
            for key in ('clean','degraded','overlay'):
                item = video[key]
                ww,hh = item['size']
                if key != 'degraded' and [ww,hh] != [w,h]:
                    raise ValueError('Clean- und Overlay-Größe müssen übereinstimmen')
                path = artifact(root,item['path'])
                if sha256(path) != item['sha256']:
                    raise ValueError(f'{path}: Datei-Hash weicht ab')
                check_video(path, ww,hh,fps,n,decode)
            if video['degraded']['source_sha256'] != video['clean']['sha256'] or video['degraded']['settings'] != cfg['sensor']:
                raise ValueError('Degradierter Stream verweist nicht auf die Originalquelle')
            if video['degraded']['bbox_scale'] != [video['degraded']['size'][0]/w, video['degraded']['size'][1]/h]:
                raise ValueError('Falsche Boxtransformation für Sensorvariante')
        if len(rows) != n:
            raise ValueError(f'Falsche Zeilenzahl ({len(rows)} statt {n})')
        actors = {f'a{i:02d}': label for i,label in enumerate(cfg['actors'])}
        for i,row in enumerate(rows):
            if row['frame'] != i or abs(row['timestamp_s']-i/fps) > 1e-9 or not math.isfinite(row['timestamp_s']):
                raise ValueError(f'Frame {i}: nicht synchron')
            if not 0 <= row['wave_regime'] <= 1 or len(row['actors']) != len(actors):
                raise ValueError(f'Frame {i}: Wellenregime oder Akteursanzahl ungültig')
            if {a['actor_id']:a['label'] for a in row['actors']} != actors:
                raise ValueError(f'Frame {i}: IDs/Klassen passen nicht zur Konfiguration')
            for a in row['actors']:
                for field in ('world_xyz_gt','orientation_xyz_rad','water_normal','velocity_m_s','relative_velocity_m_s'):
                    vector(a[field], 3, field)
                vector([a['water_height_m'],a['head_water_offset_m']], 2, 'water')
                if not isinstance(a['motion_state'],str) or type(a['submerged_head_center']) is not bool:
                    raise ValueError(f'Frame {i}: Zustandsformat')
                if set(a['views']) != set(CAMERAS):
                    raise ValueError(f'Frame {i}: unvollständige Ansichten')
                for view in a['views'].values():
                    box = view['bbox_xyxy_px']
                    state = view['visibility']
                    if type(view['visible']) is not bool or (box is not None) != view['visible'] or (state == 'visible') != view['visible']:
                        raise ValueError(f'Frame {i}: Sichtbarkeitswiderspruch')
                    if state not in ('visible','out_of_frame','occluded_or_submerged'):
                        raise ValueError(f'Frame {i}: unbekannter Sichtbarkeitszustand')
                    counts = view['sample_counts']
                    if set(counts) != {'total','visible','outside','underwater','blocked'} or any(type(x) is not int or x < 0 for x in counts.values()) or sum(v for k,v in counts.items() if k != 'total') != counts['total']:
                        raise ValueError(f'Frame {i}: ungültige Sichtbarkeitszählung')
                    if box is not None:
                        vector(box,4,'bbox_xyxy_px')
                        x0,y0,x1,y1 = box
                        if not (0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h):
                            raise ValueError(f'Frame {i}: Box außerhalb des Bilds')
        return meta
    except (KeyError, TypeError, AttributeError, IndexError) as exc:
        raise ValueError(f'{root}: unvollständige oder ungültige Metadaten: {exc}') from exc


def sensor_image(image, cfg, seed):
    w,h = image.size
    sensor = cfg['sensor']
    size = (max(2,round(w*sensor['scale']/2)*2),max(2,round(h*sensor['scale']/2)*2))
    image = ImageEnhance.Contrast(image.resize(size,Image.Resampling.LANCZOS)).enhance(sensor['contrast'])
    if sensor['blur']:
        image = image.filter(ImageFilter.GaussianBlur(sensor['blur']))
    rng = Random(seed)
    if sensor['glare']:
        glint = Image.new('RGB',size, (0,0,0))
        draw = ImageDraw.Draw(glint)
        for _ in range(7):
            x,y = rng.randrange(size[0]),rng.randrange(size[1])
            r = rng.randrange(2,max(3,size[0]//10))
            draw.ellipse((x-r,y-r//4,x+r,y+r//4),fill=(244,241,207))
        from PIL import ImageChops
        image = ImageChops.add(image,glint.filter(ImageFilter.GaussianBlur(1.5)).point(lambda k: int(k*sensor['glare'])))
    if sensor['noise']:
        pixels = bytes(min(255,max(0,p+round(rng.gauss(0,sensor['noise'])))) for p in image.tobytes())
        image = Image.frombytes('RGB',size,pixels)
    return image


def overlay(image, row, camera):
    draw = ImageDraw.Draw(image)
    draw.rectangle((0,0,image.width,15),fill='#15171f')
    draw.text((4,2),f"Simulator-GT | f{row['frame']:03d} | {row['timestamp_s']:.3f} s | {camera}",fill='white')
    for actor in row['actors']:
        box = actor['views'][camera]['bbox_xyxy_px']
        if box:
            color = PALETTE[actor['label']]
            draw.rectangle(tuple(box),outline=color,width=1)
            draw.text((max(0,min(box[0],image.width-95)),max(17,box[1]-10)),actor['actor_id']+' '+actor['label'],fill=color,
                      stroke_width=1,stroke_fill='black',font_size=8)
    return image


def encode(frames, output, fps, crf):
    subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-threads','2','-framerate',str(fps),'-start_number','0',
                    '-i',str(frames/'%06d.png'),'-c:v','libx264','-threads','2','-pix_fmt','yuv420p','-preset','fast',
                    '-crf',str(crf),'-movflags','+faststart',str(output)], check=True)


def render(config, destination, *, blender='blender', engine='cycles', samples=4, keep_frames=False):
    cfg = load(config) if not isinstance(config, dict) else validate(config)
    destination = Path(destination).resolve()
    if destination.exists():
        meta = check_episode(destination)
        expected_engine = {'cycles':'CYCLES','eevee':'BLENDER_EEVEE','preview':'RASTER_PREVIEW'}[engine]
        if meta['config_sha256'] != digest(cfg) or meta['engine'] != expected_engine or meta['samples'] != (1 if engine == 'preview' else samples):
            raise ValueError(f'{destination}: bereits vorhanden, aber andere Parameter')
        return meta, False
    if samples < 1:
        raise ValueError('samples muss positiv sein')
    destination.parent.mkdir(parents=True, exist_ok=True)
    started = time.perf_counter()
    with TemporaryDirectory(prefix='.staging-',dir=destination.parent) as tmp:
        root = Path(tmp)/destination.name
        root.mkdir()
        dump(root/'config.json',cfg)
        log = destination.parent/(destination.name+'.render.log')
        if engine == 'preview':
            from .preview import render_preview
            render_preview(cfg,root)
        else:
            with log.open('w',encoding='utf-8') as stream:
                try:
                    subprocess.run([blender,'-b','--factory-startup','--python-exit-code','1','-t',os.environ.get('OCEAN_BLENDER_THREADS','0'),'--python',str(SCRIPT),
                                    '--',str(root/'config.json'),str(root),'--engine',engine,'--samples',str(samples)],
                                   stdout=stream,stderr=subprocess.STDOUT,check=True)
                except (OSError,subprocess.CalledProcessError) as exc:
                    raise RuntimeError(f'Blender fehlgeschlagen, siehe {log}') from exc
        meta, rows = read_episode(root)
        (root/'videos').mkdir()
        for i,camera in enumerate(CAMERAS):
            source = root/'frames'/camera
            variants = {key: root/key/camera for key in ('degraded','overlay')}
            for directory in variants.values():
                directory.mkdir(parents=True)
            for row in rows:
                file = f"{row['frame']:06d}.png"
                with Image.open(source/file) as frame:
                    rgb = frame.convert('RGB')
                low = sensor_image(rgb,cfg,cfg['seed']*1000003+i*10007+row['frame'])
                low.save(variants['degraded']/file)
                overlay(rgb,row,camera).save(variants['overlay']/file)
            items = {}
            for key,directory in {'clean':source,**variants}.items():
                video = root/'videos'/f'{camera}-{key}.mp4'
                encode(directory,video,cfg['fps'],cfg['sensor']['crf'] if key == 'degraded' else 17)
                items[key] = {'path':video.relative_to(root).as_posix(),'sha256':sha256(video),
                              'size':list(low.size) if key == 'degraded' else [cfg['width'],cfg['height']]}
            items['degraded'].update(source_sha256=items['clean']['sha256'], settings=cfg['sensor'],
                                     bbox_scale=[low.width/cfg['width'],low.height/cfg['height']])
            meta['videos'][camera] = items
        if not keep_frames:
            for name in ('frames','degraded','overlay'):
                shutil.rmtree(root/name)
        meta['elapsed_seconds'] = round(time.perf_counter()-started,3)
        dump(root/'episode.json',meta)
        check_episode(root,decode=True)
        root.rename(destination)
    return meta, True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    r = sub.add_parser('render')
    r.add_argument('--config',default='configs/scene_defaults.json')
    r.add_argument('--output',type=Path,default=Path('outputs/demo'))
    render_args(r)
    c = sub.add_parser('validate')
    c.add_argument('episode',type=Path)
    c.add_argument('--decode',action='store_true')
    args = parser.parse_args()
    if args.command == 'render':
        meta, created = render(args.config,args.output,blender=args.blender,engine=args.engine,samples=args.samples)
        print(f"{meta['episode_id']}: {'gerendert' if created else 'validiert (Resume)'}; {meta['elapsed_seconds']} s")
    else:
        meta = check_episode(args.episode, args.decode)
        print(f"{meta['episode_id']}: gültig; {meta['config']['frames']} Frames × 3 Kameras")


def render_args(parser):
    parser.add_argument('--blender',default='blender')
    parser.add_argument('--engine',choices=('cycles','eevee','preview'),default='cycles')
    parser.add_argument('--samples',type=int,default=4)


if __name__ == '__main__':
    main()
