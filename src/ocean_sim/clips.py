"""Frame-aligned track crops, and features explicitly derived from simulator GT."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import math
from random import Random
import statistics as st
import subprocess

from PIL import Image, ImageOps

from .config import LABELS
from .dataset import open_manifest
from .episode import frame_path, read_episode, sensor_image, sensor_seed, sensor_size

FEATURES = ('speed_xy_mean', 'speed_xy_sd', 'head_offset_mean', 'head_offset_sd',
            'pitch_abs_mean', 'pitch_sd', 'visible_ratio', 'head_submersion_ratio')


@dataclass(frozen=True)
class Clip:
    episode_id: str
    actor_id: str
    label: str
    condition: str
    split: str
    camera: str
    start: int
    frames: int

    @property
    def key(self):
        return f'{self.episode_id}/{self.camera}/{self.actor_id}/{self.start:06d}'


@lru_cache(maxsize=4)
def decoded(path, w, h, n):
    expected = w*h*3*n
    if expected > 256*1024**2:
        raise ValueError('Episode zu groß für den In-Memory-Decoder (256 MiB); in kürzere Episoden sharden')
    data = subprocess.check_output(['ffmpeg','-nostdin','-v','error','-xerror','-threads','2','-i',str(path),
                                    '-map','0:v:0','-threads','1','-f','rawvideo','-pix_fmt','rgb24','-'])
    if len(data) != expected:
        raise ValueError(f'{path}: {len(data)} statt {expected} Bytes dekodiert')
    return data


def crop_box(boxes, width, height, padding=2.3, min_size=18):
    if not boxes:
        return None
    x0 = min(b[0] for b in boxes)
    y0 = min(b[1] for b in boxes)
    x1 = max(b[2] for b in boxes)
    y1 = max(b[3] for b in boxes)
    edge = min(width,height,max(min_size,math.ceil(padding*max(x1-x0,y1-y0))))
    left = min(width-edge,max(0,round((x0+x1-edge)/2)))
    top = min(height-edge,max(0,round((y0+y1-edge)/2)))
    return left,top,left+edge,top+edge


def crop(image, box, size):
    return image.crop(box).resize((size,size),Image.Resampling.LANCZOS)


def water_crop_box(boxes, meta, camera, variant='clean', padding=2.3):
    """Crop inside the declared water band, retaining full-stream pixel coordinates."""
    if meta.get('media_profile') == 'water-frames':
        source_w, source_h = meta['cameras'][camera]['size']
        w,h = sensor_size(source_w, source_h, meta['config']['sensor']['scale']) if variant == 'degraded' else (source_w, source_h)
        sx,sy = w/source_w, h/source_h
    else:
        stream=meta['videos'][camera][variant]
        sx,sy=stream.get('bbox_scale',(1,1))
        w,h=stream['size']
    x0,y0,x1,y1=meta['cameras'][camera].get('water_band_xyxy_px',[0,0,meta['config']['width'],meta['config']['height']])
    left,top,right,bottom=round(x0*sx),round(y0*sy),min(w,round(x1*sx)),min(h,round(y1*sy))
    shifted=[]
    for box in boxes:
        if box is None:
            continue
        bx,by,ex,ey=box
        clipped=(max(0,bx*sx-left),max(0,by*sy-top),min(right-left,ex*sx-left),min(bottom-top,ey*sy-top))
        if clipped[0]<clipped[2] and clipped[1]<clipped[3]:
            shifted.append(clipped)
    box=crop_box(shifted,right-left,bottom-top,padding,min_size=max(8,round(18*sx)))
    return None if box is None else (left+box[0],top+box[1],left+box[2],top+box[3])


def episode_image(path, meta, camera, index, variant='clean'):
    if not 0 <= index < meta['config']['frames']:
        raise IndexError(index)
    if meta.get('media_profile') == 'water-frames':
        if variant not in ('clean','degraded'):
            raise ValueError(f'Unbekannte Trainingsvariante: {variant}')
        with Image.open(path/frame_path(camera, index)) as file:
            rgb = file.convert('RGB')
        return sensor_image(rgb,meta['config'],sensor_seed(meta['config'],camera,index)) if variant == 'degraded' else rgb
    video = meta['videos'][camera][variant]
    w,h = video['size']
    stride = w*h*3
    data = decoded(path/video['path'],w,h,meta['config']['frames'])
    return Image.frombytes('RGB',(w,h),data[index*stride:(index+1)*stride])


class ClipSource:
    def __init__(self, root):
        self.root,self.manifest = open_manifest(root)
        self.records = {}
        for e in self.manifest['episodes']:
            path = self.root/'episodes'/e['episode_id']
            self.records[e['episode_id']] = (e,path,*read_episode(path))

    def iter_clips(self, split, frames=16, stride=8, camera='C-M', condition=None):
        if frames < 2 or stride < 1:
            raise ValueError('frames >= 2 und stride >= 1 erforderlich')
        for eid,(e,_,_,rows) in self.records.items():
            if e['split'] != split or condition is not None and e['condition'] != condition:
                continue
            for start in range(0,len(rows)-frames+1,stride):
                for ai,a in enumerate(rows[start]['actors']):
                    if any(row['actors'][ai]['views'][camera]['visible'] for row in rows[start:start+frames]):
                        yield Clip(eid,a['actor_id'],a['label'],e['condition'],split,camera,start,frames)

    def image(self, eid, name, variant, index):
        _,path,meta,_ = self.records[eid]
        return episode_image(path,meta,name,index,variant)

    def tracks(self, clip):
        _,_,_,rows = self.records[clip.episode_id]
        ai = int(clip.actor_id[1:])
        return [r['actors'][ai] for r in rows[clip.start:clip.start+clip.frames]]

    def images(self, clip, variant='clean', size=112, flip=False):
        _,_,meta,_ = self.records[clip.episode_id]
        boxes = [track['views'][clip.camera]['bbox_xyxy_px'] for track in self.tracks(clip)]
        box = water_crop_box(boxes,meta,clip.camera,variant)
        if box is None:
            raise ValueError(f'{clip.key}: keine sichtbare Box')
        images = [crop(self.image(clip.episode_id,clip.camera,variant,i),box,size) for i in range(clip.start,clip.start+clip.frames)]
        return [ImageOps.mirror(x) for x in images] if flip else images

    def features(self, clip):
        tracks = self.tracks(clip)
        speeds = [math.hypot(*v['velocity_m_s'][:2]) for v in tracks]
        depths = [v['head_water_offset_m'] for v in tracks]
        pitches = [abs(v['orientation_xyz_rad'][0]) for v in tracks]
        visible = [v['views'][clip.camera]['visible'] for v in tracks]
        under = [v['submerged_head_center'] for v in tracks]
        return [st.mean(speeds),st.pstdev(speeds),st.mean(depths),st.pstdev(depths),st.mean(pitches),st.pstdev(pitches),
                st.mean(visible),st.mean(under)]


def flip_for(seed, epoch, index):
    return Random(seed*1000003 + epoch*10007 + index).random() < .5


def tensor_example(source, clip, torch, variant='clean', size=112, flip=False):
    images = source.images(clip,variant,size,flip)
    data = bytearray(b''.join(im.tobytes() for im in images))
    frames = torch.frombuffer(data,dtype=torch.uint8).reshape(len(images),size,size,3).permute(0,3,1,2)
    return frames.float()/127.5-1, torch.tensor(source.features(clip),dtype=torch.float32), LABELS.index(clip.label)
