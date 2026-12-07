"""Render one bounded V4 preview and produce a local visual review package."""
import argparse
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw
from ocean_sim.clips import crop, crop_box
from ocean_sim.config import CAMERAS, dump, load
from ocean_sim.episode import check_episode, frame_path, read_episode, render, replay_video


def check_control(meta, reference):
    if any(meta.get(k) != reference.get(k) for k in ('config', 'cameras', 'samples', 'engine', 'cycles_device', 'blender')):
        raise ValueError('Control must have matching scene, cameras and render settings')


def matched_crop(actors, camera, width, height):
    boxes = [actor['views'][camera]['bbox_xyxy_px'] for actor in actors]
    boxes = [box for box in boxes if box is not None]
    return crop_box(boxes, width, height, padding=1.5, min_size=24) if boxes else None


def evidence(episode, output, *, control=None):
    meta = check_episode(episode, decode=True)
    _, labels = read_episode(episode)
    if meta.get('quality_status') != 'preview_unapproved':
        raise ValueError('Expected a V4 quality preview')
    reference = control_labels = None
    if control is not None:
        reference = check_episode(control, decode=True)
        check_control(meta, reference)
        _, control_labels = read_episode(control)
    output.mkdir(parents=True, exist_ok=False)
    index = len(labels)//2
    width, height = meta['cameras']['C-M']['size']
    modes = [(meta['asset_version'], episode)]
    if reference is not None:
        modes.insert(0, (reference['asset_version'], control))
    sheet = Image.new('RGB', (width, len(modes)*3*(height+22)), '#172627')
    drawing = ImageDraw.Draw(sheet)
    for mode, root in modes:
        for camera in CAMERAS:
            y = (modes.index((mode, root))*3+CAMERAS.index(camera))*(height+22)
            with Image.open(root/frame_path(camera, index)) as image:
                sheet.paste(image.convert('RGB'), (0,y+22))
            drawing.text((10,y+4), f'{mode} | {camera} | frame {index}', fill='white')
    sheet.save(output/'comparison.png')
    tile = 160
    actors = labels[index]['actors']
    grid = Image.new('RGB', (tile*len(actors), (tile+24)*len(CAMERAS)), '#172627')
    draw = ImageDraw.Draw(grid)
    for ci, camera in enumerate(CAMERAS):
        with Image.open(episode/frame_path(camera,index)) as image:
            for ai, actor in enumerate(actors):
                box = actor['views'][camera]['bbox_xyxy_px']
                x,y = ai*tile, ci*(tile+24)
                draw.text((x+4,y+4), f'{camera} | {actor["actor_id"]}', fill='white')
                if box:
                    cropped = image.crop(crop_box([box], width, height)).convert('RGB')
                    cropped.thumbnail((tile,tile), Image.Resampling.LANCZOS)
                    grid.paste(cropped, (x+(tile-cropped.width)//2,y+24+(tile-cropped.height)//2))
                else:
                    draw.text((x+4,y+32), 'Nicht sichtbar', fill='white')
    grid.save(output/'reference-crops.png')
    for camera in CAMERAS:
        replay_video(episode, camera, output/f'{camera}.mp4')
    if control is not None and control_labels is not None:
        # Same pixel crop on both sides; magnification is for review, not extra detail.
        grid = Image.new('RGB', (tile*len(actors), (tile+24)*len(CAMERAS)*2), '#172627')
        draw = ImageDraw.Draw(grid)
        for ci, camera in enumerate(CAMERAS):
            old = {actor['actor_id']: actor for actor in control_labels[index]['actors']}
            for mi, (_, root) in enumerate(modes):
                with Image.open(root/frame_path(camera, index)) as frame:
                    for ai, actor in enumerate(actors):
                        box = matched_crop([old[actor['actor_id']], actor], camera, width, height)
                        x, y = ai*tile, (2*ci+mi)*(tile+24)
                        draw.text((x+4,y+4), f'{camera} {"before" if mi == 0 else "after"} | {actor["actor_id"]}', fill='white')
                        if box is not None:
                            grid.paste(crop(frame, box, tile).convert('RGB'), (x,y+24))
        grid.save(output/'matched-crops.png')
        replay_video(control, 'C-M', output/'C-M-before.mp4')
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-n', '-i', str(output/'C-M-before.mp4'),
                        '-i', str(output/'C-M.mp4'), '-filter_complex', 'hstack', '-c:v', 'libx264',
                        '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(output/'C-M-comparison.mp4')], check=True)
    dump(output/'review.json', {'recipe_sha256':meta['render_recipe_sha256'],
        'status':'preview_unapproved','frame':index,'crop_source':'simulator_reference_boxes_not_runtime',
        'synchronized_cameras':list(CAMERAS), 'render_seconds':meta.get('elapsed_seconds'),
        'control_recipe_sha256':reference.get('render_recipe_sha256') if reference is not None else None})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('output', type=Path)
    p.add_argument('--blender')
    p.add_argument('--recipe', type=Path, default=Path('configs/render_v4.json'))
    p.add_argument('--config', type=Path, default=Path('configs/scene_defaults.json'))
    p.add_argument('--frames', type=int, default=12)
    p.add_argument('--samples', type=int, default=2)
    p.add_argument('--width', type=int, choices=(640, 960, 1280), default=640)
    p.add_argument('--timeout-s', type=float, default=240)
    p.add_argument('--existing', type=Path, help='Prepare evidence from an existing V4 episode')
    p.add_argument('--control', type=Path, help='Existing matched V3 control')
    args = p.parse_args()
    if args.existing is None and not args.blender:
        p.error('--blender or --existing required')
    cfg = load(args.config)
    cfg.update(width=args.width, height=args.width*9//16, frames=args.frames)
    if args.existing is None:
        episode = args.output/'episode'
        render(cfg, episode, blender=args.blender, samples=args.samples, media_profile='water-frames',
               recipe=args.recipe, timeout_s=args.timeout_s)
        control = args.control or args.output/'v3-control'
        if args.control is None:
            render(cfg, control, blender=args.blender, samples=args.samples, media_profile='water-frames', timeout_s=args.timeout_s)
        target = args.output/'review'
    else:
        episode, control, target = args.existing, args.control, args.output
    evidence(episode, target, control=control)
    print(target.resolve())


if __name__ == '__main__':
    main()
