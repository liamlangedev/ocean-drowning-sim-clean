"""Dependency-light raster preview; deliberately not a Blender render or acceptance proof."""
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw

from .config import digest, dump
from .physics import Actor, Ocean, cameras, cropped_camera, in_image, project, roi_points, water_render_box


def add(x,y,z=1):
    return tuple(a+z*b for a,b in zip(x,y))


def frame_image(cfg, ocean, camera, actors, tracks, t):
    w,h=camera['size']
    # Scanline palette plus projected wave strips; no photometric claims.
    im=Image.new('RGB',(w,h),'#84aecd')
    draw=ImageDraw.Draw(im)
    light=cfg['light']['energy']
    for j in reversed(range(35)):
        y=-4+j*.58 if j<27 else 13+(j-27)**2*1.6
        for i in range(-24,24):
            x=i*.62
            pts=[ocean.surface(a,b,t) for a,b in ((x,y),(x+.62,y),(x+.62,y+.61),(x,y+.61))]
            uv=[project(camera,p) for p,_ in pts]
            if all(p is not None for p in uv):
                normal=pts[0][1]
                shine=max(0,normal[2]-.65+normal[0]*.85+normal[1]*.2)
                color=(int(14+49*shine+3*light),int(67+83*shine+4*light),int(98+82*shine+4*light))
                draw.polygon(uv,fill=color)
    mask=Image.new('I',(w,h),0)
    ids=ImageDraw.Draw(mask)
    indexed=sorted(enumerate(zip(actors,tracks)), key=lambda a:a[1][1]['world_xyz_gt'][1],reverse=True)
    sampled={}
    for idx,(a,p) in indexed:
        head=p['world_xyz_gt']
        s=a.scale
        theta,_,yaw=p['orientation_xyz_rad']
        spine=(math.sin(yaw)*math.sin(theta),-math.cos(yaw)*math.sin(theta),-math.cos(theta))
        across=(math.cos(yaw),math.sin(yaw),0)
        chest=add(head,spine,.24*s)
        hip=add(head,spine,.65*s)
        skin=(round(100+135*a.skin),round(77+93*a.skin),round(56+68*a.skin))
        suit=tuple(round(38+83*(1+math.sin(a.suit_hue*math.tau+i*2.1))/2) for i in range(3))
        parts=[(hip,.15*s,suit),(add(head,spine,.42*s),.22*s,suit)]
        for sign,angle in zip((-1,1),p['arm_angles']):
            for j in range(1,6):
                f=j/5
                arm=add(chest,across,sign*(.19+.40*f)*s)
                parts.append(((arm[0]+.10*math.sin(angle)*f,arm[1]+.15*math.sin(angle)*f,
                               arm[2]+math.sin(angle)*.35*f),.062*s,skin))
        parts += [(head,.127*s,skin),((head[0],head[1],head[2]+.066*s),.093*s,(40,31,29))]
        out=under=0
        for loc,r,color in parts:
            uv=project(camera,loc)
            if not in_image(camera,uv):
                out+=1
                continue
            surface=ocean.surface(loc[0],loc[1],t)[0][2]
            top=loc[2]+r
            if top <= surface:
                under+=1
                continue
            radius=max(1,abs(project(camera,(loc[0],loc[1],top))[1]-uv[1]))
            low=uv[1]+radius
            water_uv=project(camera,(loc[0],loc[1],surface))
            if loc[2]-r < surface and water_uv is not None:
                low=min(low,max(uv[1]-radius+.5,water_uv[1]))
            box=(uv[0]-radius,uv[1]-radius,uv[0]+radius,low)
            draw.ellipse(box,fill=color)
            ids.ellipse(box,fill=idx+1)
        sampled[idx]=(out,under,len(parts))
    # Derive visible boxes from the actual preview ID raster, not guessed rectangles.
    pixels_by_actor=[[] for _ in tracks]
    for i,v in enumerate(mask.get_flattened_data()):
        if v:
            pixels_by_actor[v-1].append((i%w,i//w))
    for idx,track in enumerate(tracks):
        pixels=pixels_by_actor[idx]
        out,under,total=sampled[idx]
        if pixels:
            xx,yy=zip(*pixels)
            box=[min(xx),min(yy),max(xx)+1,max(yy)+1]
        else:
            box=None
        count=max(0,total-out-under)
        track['views'][camera['name']]={'bbox_xyxy_px':box,'visible':bool(box),
            'visibility':'visible' if box else ('out_of_frame' if out==total else 'occluded_or_submerged'),
            'sample_counts':{'total':total,'visible':count if box else 0,'outside':out,'underwater':under,
                             'blocked':0 if box else count}}
    return im


def render_preview(cfg, root, *, water_only=False):
    waves=Ocean(cfg)
    actors=[Actor(cfg,i) for i in range(len(cfg['actors']))]
    cams=cameras(cfg)
    if water_only:
        cams = {name: cropped_camera(cam, water_render_box(cam)) for name, cam in cams.items()}
    for name in cams:
        (root/'frames'/name).mkdir(parents=True)
    with (root/'labels.jsonl').open('w',encoding='utf-8') as stream:
        for f in range(cfg['frames']):
            t=f/cfg['fps']
            tracks=[dict(a.sample(waves,t),views={}) for a in actors]
            for name, cam in cams.items():
                frame_image(cfg,waves,{**cam,'name':name},actors,tracks,t).save(root/'frames'/name/f'{f:06d}.png')
            stream.write(json.dumps({'frame':f,'timestamp_s':t,'wave_regime':waves.regime(t),'actors':tracks})+'\n')
    dump(root/'episode.json',{'schema_version':1,'episode_id':root.name,'seed':cfg['seed'],'config':cfg,
         'config_sha256':digest(cfg),'simulator':'ocean-drowning-sim/0.1','asset_version':'raster-preview-v1',
         'blender':'nicht verwendet (Raster-Vorschau)','engine':'RASTER_PREVIEW','samples':1,'cameras':cams,
         'projection':{name:{'roi_inside':all(in_image(cam,project(cam,p)) for p in roi_points(cfg)),
                           'max_error_px':None} for name,cam in cams.items()},'labels':'labels.jsonl','videos':{},
         'conditions':{'wave_amplitude':cfg['wave']['amplitude'],'light_energy':cfg['light']['energy'],
                       'distance_m':cfg['camera']['distance'],'fov_degrees':cfg['camera']['fov_degrees']}})
