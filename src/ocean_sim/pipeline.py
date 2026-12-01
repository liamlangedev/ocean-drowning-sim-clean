"""One-command smoke/demo and reproducible pilot export, without training by default."""
import argparse
import json
from pathlib import Path

from .clips import ClipSource
from .config import dump, load
from .dataset import build, open_manifest
from .episode import check_episode, render, render_args, sha256
from .evaluate import baselines
from .teachable import prepare


def build_pilot(output, cfg, *, count, seed_start, frames, small, blender, engine, samples, media_profile):
    if frames < 16:
        raise ValueError('Der Pilot für Video/Teachable Machine benötigt mindestens 16 Frames')
    output = Path(output)
    dataset = output/'dataset'
    build(dataset,cfg,count=count,seed_start=seed_start,frames=frames,small=small,
          blender=blender,engine=engine,samples=samples,shard=0,shards=1,media_profile=media_profile)
    # Fresh frames are decoded during render; resumed frames are checked against their hashes.
    open_manifest(dataset,check=media_profile == 'video')
    package = output/'teachable-machine'
    if package.exists():
        prior = json.loads((package/'examples.json').read_text(encoding='utf-8'))
        if prior['dataset_manifest_sha256'] != sha256(dataset/'manifest.json'):
            raise ValueError('Teachable-Machine-Ordner stammt von einem anderen Datensatz; neuen Ausgabeordner nutzen')
        print(f'Bestehender Teachable-Machine-Export bleibt erhalten: {package}')
    else:
        print(prepare(dataset,package))
    dump(output/'baselines.json',baselines(ClipSource(dataset)))
    print(f'Pilot bereit: {dataset}; Baselines: {output / "baselines.json"}')
    return dataset, package


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('stage',choices=('demo','pilot'))
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--config',default='configs/scene_defaults.json')
    p.add_argument('--count',type=int,default=8)
    p.add_argument('--frames',type=int,default=24)
    p.add_argument('--small',action='store_true')
    p.add_argument('--seed-start',type=int,default=200)
    render_args(p)
    a=p.parse_args()
    cfg=load(a.config)
    if a.stage=='demo':
        cfg['frames']=a.frames
        render(cfg,a.output,blender=a.blender,engine=a.engine,samples=a.samples,media_profile=a.media_profile)
        meta=check_episode(a.output,decode=True)
        if a.media_profile == 'water-frames':
            print(f"Demo bereit: {a.output/'frames'}; MP4 optional via ocean_sim.episode replay")
            return
        from PIL import Image
        import subprocess
        stream=meta['videos']['C-M']['clean']['path']
        first=a.output/'C-M-first.png'
        subprocess.run(['ffmpeg','-nostdin','-v','error','-y','-i',str(a.output/stream),'-frames:v','1',str(first)],check=True)
        camera=meta['cameras']['C-M']
        with Image.open(first) as image:
            band=camera.get('water_band_xyxy_px',[0,0,*image.size])
            image.crop(tuple(band)).save(a.output/'C-M-water-band.png')
        print(f'Demo bereit: {a.output}; C-M-first.png und C-M-water-band.png zum Vergleich')
        return
    if a.frames<16:
        p.error('Der Pilot für Video/Teachable Machine benötigt mindestens 16 Frames')
    build_pilot(a.output,cfg,count=a.count,seed_start=a.seed_start,frames=a.frames,small=a.small,
                blender=a.blender,engine=a.engine,samples=a.samples,media_profile=a.media_profile)


if __name__=='__main__':
    main()
