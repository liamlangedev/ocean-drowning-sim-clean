"""Build the full-screen pitch deck (English, beach theme, HTML slides) from a rendered pilot.

    python scripts/build_deck.py outputs/hd --auto-teachable outputs/hd/auto-teachable --output outputs/deck \
        --closeups outputs/closeup

Close-ups: `blender_episode.py --closeup C-M:<region>:3` re-renders only the region with the people at 3x resolution
(`python scripts/build_deck.py outputs/hd --regions` prints the regions). Without them the builder upscales the 720p video.
Keys: → / space next, ← back, F fullscreen. `?still#7` shows slide 7 without animation (screenshots/PDF).
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from build_presentation import collect  # noqa: E402
from ocean_sim.episode import encode  # noqa: E402
from ocean_sim.triangulate import episode_map  # noqa: E402

CLASSES = {'swimming': ('Swimming', '#61dafb', 'Moves forward with a steady front-crawl stroke.'),
           'treading_safe': ('Treading water', '#91f581', 'Upright and calm, head stays above the surface.'),
           'active_drowning': ('Active drowning', '#ffad50', 'Upright, arms striking the water, head dipping under.'),
           'passive_drowning': ('Passive drowning', '#ef87eb', 'Face down, motionless, slowly sinking.')}
MODELS = {'majority': ('Always guess one class', 'Predicting the same class every time: the floor.'),
          'image': ('Image model (single frame)', 'Frozen DINOv2 backbone with a small head, Teachable Machine recipe.'),
          'sim': ('Simulator motion (ceiling)', 'Uses the exact 3D motion from the simulation instead of the camera image.')}
CONDITIONS = {'low_variation': 'Calm sea', 'variable': 'Changing sea', 'holdout': 'Heavy sea (never trained)'}
ZOOM = (1440, 810)


def region(rows, width=1280, height=720):
    """16:9 box around every visible person of camera C-M over the whole episode."""
    boxes = [a['views']['C-M']['bbox_xyxy_px'] for r in rows for a in r['actors']]
    boxes = [b for b in boxes if b]
    x0, y0, x1, y1 = (f(b[i] for b in boxes) for i, f in ((0, min), (1, min), (2, max), (3, max)))
    w = max(480, (x1-x0)+90)
    h = w*9/16
    if h < (y1-y0)+70:
        h = (y1-y0)+70
        w = h*16/9
    left, top = max(0, min(width-w, (x0+x1)/2-w/2)), max(0, min(height-h, (y0+y1)/2-10-h/2))
    return round(left), round(top), round(left+w), round(top+h)


def frames_of(video, folder):
    folder.mkdir(parents=True, exist_ok=True)
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(video), '-start_number', '0', str(folder/'%06d.png')], check=True)
    return sorted(folder.glob('*.png'))


def closeups(pilot, eid, media, sharp_root, tmp):
    """Write <eid>-zoom-{clean,overlay,degraded}.mp4 and return the close-up frames, labels, region, fps and source."""
    root = pilot/'dataset/episodes'/eid
    meta = json.loads((root/'episode.json').read_text(encoding='utf-8'))
    rows = [json.loads(line) for line in (root/'labels.jsonl').read_text(encoding='utf-8').splitlines()]
    box = region(rows, meta['config']['width'], meta['config']['height'])
    sharp = sorted((sharp_root/eid/'frames/C-M').glob('*.png')) if sharp_root else []
    source = 'blender-closeup-3x'
    if len(sharp) != len(rows):
        sharp, source = frames_of(root/'videos/C-M-clean.mp4', tmp/f'{eid}-full'), 'upscaled-720p'
    fps = meta['config']['fps']
    clean, over = tmp/f'{eid}-clean', tmp/f'{eid}-overlay'
    clean.mkdir()
    over.mkdir()
    images = []
    k = ZOOM[0]/(box[2]-box[0])
    for row, path in zip(rows, sharp):
        with Image.open(path) as im:
            im = im.convert('RGB')
            if source == 'upscaled-720p':
                im = im.crop(box)
            im = im.resize(ZOOM, Image.Resampling.LANCZOS)
        im.save(clean/f"{row['frame']:06d}.png")
        images.append(im)
        marked = im.copy()
        draw = ImageDraw.Draw(marked)
        for actor in row['actors']:
            b = actor['views']['C-M']['bbox_xyxy_px']
            if not b:
                continue
            name, color, _ = CLASSES[actor['label']]
            x0, y0, x1, y1 = ((b[0]-box[0])*k, (b[1]-box[1])*k, (b[2]-box[0])*k, (b[3]-box[1])*k)
            draw.rectangle((x0, y0, x1, y1), outline=color, width=4)
            draw.text((max(4, min(x0, ZOOM[0]-260)), max(4, y0-36)), name, fill=color, font_size=28, stroke_width=3, stroke_fill='#06202c')
        marked.save(over/f"{row['frame']:06d}.png")
    encode(clean, media/f'{eid}-zoom-clean.mp4', fps, 16)
    encode(over, media/f'{eid}-zoom-overlay.mp4', fps, 16)
    low = meta['videos']['C-M']['degraded']
    sx, sy = low['bbox_scale']
    crop = (f"crop={round((box[2]-box[0])*sx)}:{round((box[3]-box[1])*sy)}:{round(box[0]*sx)}:{round(box[1]*sy)},"
            f"scale={ZOOM[0]}:{ZOOM[1]}:flags=bicubic")
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', str(root/low['path']), '-vf', crop, '-c:v', 'libx264', '-pix_fmt', 'yuv420p',
                    '-crf', '18', '-movflags', '+faststart', str(media/f'{eid}-zoom-degraded.mp4')], check=True)
    return images, rows, box, fps, source


def class_tiles(images, rows, box, fps, media, tmp, size=600):
    k = ZOOM[0]/(box[2]-box[0])
    for index, actor in enumerate(rows[0]['actors']):
        boxes = [r['actors'][index]['views']['C-M']['bbox_xyxy_px'] for r in rows]
        boxes = [b for b in boxes if b]
        x0, y0, x1, y1 = (f(b[i] for b in boxes) for i, f in ((0, min), (1, min), (2, max), (3, max)))
        side = min(ZOOM[1], max(1.3*max(x1-x0, y1-y0)+46, 120)*k)
        cx, cy = ((x0+x1)/2-box[0])*k, ((y0+y1)/2-box[1])*k
        left, top = max(0, min(ZOOM[0]-side, cx-side/2)), max(0, min(ZOOM[1]-side, cy-side/2))
        folder = tmp/f"tile-{actor['label']}"
        folder.mkdir()
        for n, im in enumerate(images):
            im.crop((round(left), round(top), round(left+side), round(top+side))).resize((size, size), Image.Resampling.LANCZOS).save(folder/f'{n:06d}.png')
        encode(folder, media/f"class-{actor['label']}.mp4", fps, 16)


DECK = r'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ocean Drowning Sim – Pitch Deck</title>
<style>
@font-face{font-family:Inter;src:url(media/InterVariable.woff2) format("woff2");font-weight:100 900;font-display:block}
:root{color-scheme:light;--sand:#f3ead8;--sand2:#eadfc8;--paper:#fffdf8;--deep:#0c3547;--deeper:#082736;--sea:#1687a0;--coral:#e4572e;
--ink:#0c3547;--ink2:#47616e;--ink3:#7d8f98;--line:#e0d4bb;--series-1:#2a78d6;--grid:#e1e0d9;--axis:#c3c2b7}
*{box-sizing:border-box;margin:0}html,body{height:100%;background:#082736;overflow:hidden}
body{font-family:Inter,system-ui,sans-serif;color:var(--ink);-webkit-font-smoothing:antialiased;font-feature-settings:"ss01","cv11"}
#stage{position:absolute;left:50%;top:50%;width:1920px;height:1080px;transform-origin:0 0;background:var(--sand);overflow:hidden}
.slide{position:absolute;inset:0;padding:104px 120px 170px;display:flex;flex-direction:column;opacity:0;visibility:hidden;background:var(--sand);
transition:opacity .5s ease,visibility 0s .5s}
.slide.active{opacity:1;visibility:visible;transition:opacity .5s ease}
.slide.dark{background:var(--deep);color:var(--sand)}
.r{opacity:0}.slide.active .r{animation:rise .75s cubic-bezier(.16,.8,.2,1) both;animation-delay:calc(var(--i,0)*80ms + 140ms)}
@keyframes rise{from{opacity:0;transform:translateY(30px)}to{opacity:1;transform:none}}
html.still .r{opacity:1!important;animation:none!important}html.still .slide{transition:none}
.hi{color:var(--sea)}.dark .hi{color:#7fd3de}.co{color:var(--coral)}
.eyebrow{display:inline-flex;align-items:center;gap:14px;font-size:22px;letter-spacing:.16em;text-transform:uppercase;color:var(--ink2);font-weight:600;margin-bottom:26px}
.eyebrow::before{content:"";width:12px;height:12px;border-radius:50%;background:var(--coral)}
.dark .eyebrow{color:#a9c6cf}
h1{font-size:150px;line-height:.95;letter-spacing:-.05em;font-weight:680}
h2{font-size:88px;line-height:1.0;letter-spacing:-.042em;font-weight:660;max-width:1560px}
.lead{font-size:33px;line-height:1.4;color:var(--ink2);max-width:1160px;margin-top:30px;letter-spacing:-.01em}
.dark .lead{color:#b9d0d7}
.chip{display:inline-flex;align-items:center;gap:12px;padding:12px 24px;border-radius:99px;border:2px solid rgba(243,234,216,.35);font-size:22px;color:#d6e4e6}
.chip b{color:var(--sand);font-weight:600}
.card{background:var(--paper);border:2px solid var(--line);border-radius:28px;padding:42px;position:relative}
.card h3{font-size:37px;letter-spacing:-.025em;font-weight:640;margin-bottom:14px}.card p{font-size:27px;line-height:1.42;color:var(--ink2)}
.cols{display:grid;gap:26px;margin-top:auto}.c3{grid-template-columns:repeat(3,1fr)}.c2{grid-template-columns:1fr 1fr}.c4{grid-template-columns:repeat(4,1fr)}
.big{font-size:94px;font-weight:680;letter-spacing:-.045em;line-height:1}.bigl{font-size:24px;color:var(--ink2);margin-top:14px;line-height:1.35}
.no{font-size:26px;color:var(--coral);font-variant-numeric:tabular-nums;margin-bottom:44px;font-weight:650}
.sea{position:absolute;left:0;right:0;bottom:0;height:118px;z-index:4;pointer-events:none}
.sea svg{position:absolute;inset:0;width:100%;height:100%}
.foot{position:absolute;left:120px;right:120px;bottom:20px;display:flex;align-items:center;gap:16px;font-size:19px;color:#bcd3d9;z-index:5}
.foot svg{width:26px;height:26px}.foot b{color:var(--sand);font-weight:600;margin-right:auto}.foot i{font-style:normal;font-variant-numeric:tabular-nums}
.split{padding:0;flex-direction:row}.split .panel{width:860px;padding:104px 90px 170px 120px;display:flex;flex-direction:column}
.split video{flex:1;min-width:0;height:100%;object-fit:cover}
.hint{display:inline-flex;align-items:center;gap:14px;font-size:22px;color:#a9c6cf}
kbd{font:inherit;font-size:19px;padding:5px 12px;border-radius:9px;border:2px solid rgba(243,234,216,.3);color:var(--sand)}
.stat{font-size:320px;font-weight:700;letter-spacing:-.06em;line-height:.9}
.src{font-size:20px;color:var(--ink3);margin-top:24px}
.flow{display:grid;grid-template-columns:repeat(5,1fr);gap:20px;margin-top:auto}
.step{padding:32px 28px 34px}.ic{width:62px;height:62px;border-radius:50%;display:grid;place-items:center;background:var(--deep);margin-bottom:26px}
.ic svg{width:30px;height:30px;stroke:var(--sand);fill:none;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
.step h3{font-size:30px}.step p{font-size:22px}.step .n{position:absolute;right:26px;top:30px;font-size:22px;color:var(--ink3);font-weight:600;font-variant-numeric:tabular-nums}
.frame{border-radius:22px;overflow:hidden;border:8px solid var(--paper);outline:2px solid var(--line);background:var(--deeper);position:relative}
.frame video{display:block;width:100%;aspect-ratio:16/9;object-fit:cover}.frame.sq video{aspect-ratio:1}
.tag{position:absolute;left:16px;top:16px;padding:9px 18px;border-radius:99px;background:var(--deep);font-size:20px;color:var(--sand);font-weight:550}
.tile h3{font-size:31px;margin:22px 0 8px;display:flex;align-items:center;gap:12px;letter-spacing:-.02em;font-weight:640}.tile p{font-size:23px;color:var(--ink2);line-height:1.38}
.sw{display:inline-block;width:18px;height:18px;border-radius:5px;outline:2px solid var(--deep);flex:none}
.seg{display:flex;flex-direction:column;gap:6px;background:var(--sand2);border-radius:20px;padding:7px}
.seg button{all:unset;cursor:pointer;padding:13px 20px;border-radius:14px;font-size:23px;color:var(--ink2);font-weight:500}
.seg button:hover{color:var(--ink)}.seg button[aria-pressed=true]{background:var(--paper);color:var(--ink);box-shadow:0 0 0 2px var(--line)}
.seg button:focus-visible{outline:3px solid var(--sea)}
.lab{font-size:18px;letter-spacing:.14em;text-transform:uppercase;color:var(--ink3);margin:20px 0 10px;font-weight:600}
.key{display:grid;gap:10px;font-size:22px;color:var(--ink2)}.key span{display:flex;align-items:center;gap:12px}
.mlist{display:grid;gap:9px;font-size:22px}.mlist div{display:grid;grid-template-columns:34px 1fr auto;align-items:center;gap:12px;color:var(--ink2)}
.mlist b{display:grid;place-items:center;width:30px;height:30px;border-radius:50%;outline:2px solid var(--deep);color:var(--deep);font-size:17px;font-weight:700}
.mlist span{font-variant-numeric:tabular-nums;color:var(--ink);font-weight:600}.mlist .lost span{color:var(--coral)}
.chart h3{font-size:30px;margin-bottom:6px}.chart .d{font-size:20px;color:var(--ink3);margin-bottom:20px}
.rows{position:relative;display:grid;gap:13px;padding-bottom:34px}
.row{display:grid;grid-template-columns:var(--lw,270px) 1fr;align-items:center;gap:18px;position:relative;z-index:1}
.row .n{color:var(--ink2);font-size:21px;text-align:right;line-height:1.2}
.track{position:relative;height:34px;display:flex;align-items:center}
.fill{height:24px;background:var(--series-1);border-radius:0 4px 4px 0;min-width:2px;width:0;transition:width 1s cubic-bezier(.2,.8,.2,1) .35s}
html.still .fill{transition:none}
.val{margin-left:12px;font-size:22px;font-weight:650;font-variant-numeric:tabular-nums}
.axis{position:absolute;left:calc(var(--lw,270px) + 18px);right:0;top:0;bottom:0;pointer-events:none}
.axis span{position:absolute;top:0;bottom:30px;width:1px;background:var(--grid)}.axis span:first-child{background:var(--axis)}
.axis em{position:absolute;bottom:0;transform:translateX(-50%);font-style:normal;font-size:17px;color:var(--ink3);font-variant-numeric:tabular-nums}
.cm{display:grid;grid-template-columns:auto repeat(4,1fr);gap:2px;font-size:20px}
.cm .h{color:var(--ink3);padding:6px;text-align:center;align-self:end;line-height:1.2}.cm .rr{color:var(--ink2);padding:6px 14px 6px 0;text-align:right;align-self:center;line-height:1.2}
.cm .c{height:76px;display:grid;place-items:center;border-radius:4px;font-weight:650;font-variant-numeric:tabular-nums;font-size:24px}
.pills{display:flex;flex-wrap:wrap;gap:14px;margin-top:40px}.pill{padding:13px 26px;border-radius:99px;border:2px solid var(--line);background:var(--paper);font-size:25px;font-weight:550}
.pill small{color:var(--ink3);font-size:19px;margin-left:8px;font-weight:450}
.road h3{display:flex;align-items:center;gap:14px}.road ul{list-style:none;padding:0;display:grid;gap:15px;margin-top:20px}
.road li{font-size:27px;color:var(--ink2);padding-left:36px;position:relative;line-height:1.35}.road li::before{content:"";position:absolute;left:0;top:16px;width:16px;height:3px;background:var(--ink3)}
.now{background:var(--deep);border-color:var(--deep);color:var(--sand)}.now p,.now li,.now .bigl{color:#b9d0d7}.now li::before{background:#7fd3de}
.badge{font-size:17px;letter-spacing:.12em;text-transform:uppercase;padding:6px 14px;border-radius:99px;background:var(--coral);color:#fff;font-weight:650}
.yes li::before{content:"✓";background:none;top:0;height:auto;width:auto;color:var(--sea);font-weight:700}.nope li::before{content:"✕";background:none;top:0;height:auto;width:auto;color:var(--coral);font-weight:700}
#bar{position:fixed;left:0;top:0;height:5px;background:var(--coral);z-index:30;transition:width .5s cubic-bezier(.2,.8,.2,1)}
#navb{position:fixed;right:22px;bottom:18px;z-index:30;display:flex;gap:8px;opacity:0;transition:opacity .3s}body:hover #navb{opacity:.85}
#navb button{all:unset;cursor:pointer;width:38px;height:38px;border-radius:50%;display:grid;place-items:center;background:var(--sand);color:var(--deep);font-size:20px;font-weight:700}
#tip{position:fixed;z-index:50;pointer-events:none;background:var(--deep);border-radius:10px;padding:10px 14px;font-size:15px;opacity:0;transition:opacity .1s;max-width:320px;color:var(--sand)}
#tip b{display:block}#tip span{color:#b9d0d7}
</style></head><body>
<div id="bar"></div>
<div id="stage">

<section class="slide dark split"><div class="panel">
<div class="r"><span class="chip"><b>Pitch deck</b> · Research demo · 100% synthetic data</span></div>
<div style="margin-top:auto"><h1 class="r">An ocean<br>built from <span class="co">code.</span></h1>
<p class="lead r">We generate the training data that does not exist: simulated people in the sea, labelled automatically, for AI that learns to tell four behaviours in the water apart.</p>
<p class="hint r" style="margin-top:40px"><kbd>→</kbd> next <kbd>F</kbd> fullscreen</p></div></div>
<video src="media/__CALM__-zoom-clean.mp4" loop muted playsinline></video></section>

<section class="slide" style="justify-content:center"><p class="eyebrow r">The problem</p>
<div class="stat r"><span data-count="300000">300,000</span><span class="co">+</span></div>
<h2 class="r" style="margin-top:22px">people drown every year.</h2>
<p class="lead r">Camera AI could support lifeguards. But what should it learn from, when it has never seen the real thing?</p>
<p class="src r">Source: WHO, Global status report on drowning prevention (December 2024), figure for 2021</p></section>

<section class="slide"><p class="eyebrow r">Why it fails today</p><h2 class="r">There is no training data for the real emergency.</h2>
<p class="lead r">A model only learns what it has seen. These are exactly the scenes you can neither film nor stage.</p>
<div class="cols c3">
<div class="card r"><div class="no">01</div><h3>No footage</h3><p>Real videos of people drowning are rare, sensitive, and never available in the volume a video model needs.</p></div>
<div class="card r"><div class="no">02</div><h3>Waves move everyone</h3><p>A safe swimmer rises and falls too. Bobbing up and down alone does not separate distress from swell.</p></div>
<div class="card r"><div class="no">03</div><h3>Hand labels fail</h3><p>Heads are a few pixels wide and vanish behind waves. Nobody can mark position and visibility reliably, frame by frame.</p></div>
</div></section>

<section class="slide dark" style="justify-content:center"><p class="eyebrow r">The idea</p>
<h1 class="r" style="max-width:1600px">What you can't film,<br><span class="co">you can simulate.</span></h1></section>

<section class="slide"><p class="eyebrow r">The solution</p><h2 class="r">One number becomes a <span class="hi">labelled sea.</span></h2>
<p class="lead r">A seed generates a complete scene. Because we build it ourselves, we know the exact truth for every frame, with zero manual work.</p>
<div class="flow">
<div class="card step r"><span class="n">01</span><div class="ic"><svg viewBox="0 0 24 24"><path d="M5 9h14M5 15h14M10 4 8 20M16 4l-2 16"/></svg></div><h3>Seed</h3><p>One number fixes waves, light, people and cameras.</p></div>
<div class="card step r"><span class="n">02</span><div class="ic"><svg viewBox="0 0 24 24"><path d="M2 9c3-4 5-4 8 0s5 4 8 0 3-2 4-1M2 16c3-4 5-4 8 0s5 4 8 0 3-2 4-1"/></svg></div><h3>Physics</h3><p>A wave field and four behaviours, fully recomputable.</p></div>
<div class="card step r"><span class="n">03</span><div class="ic"><svg viewBox="0 0 24 24"><path d="m12 3 8 4.5v9L12 21l-8-4.5v-9zM12 12l8-4.5M12 12v9M12 12 4 7.5"/></svg></div><h3>3D render</h3><p>Blender renders three synchronised shore cameras in 720p.</p></div>
<div class="card step r"><span class="n">04</span><div class="ic"><svg viewBox="0 0 24 24"><path d="M4 8V4h4M16 4h4v4M20 16v4h-4M8 20H4v-4"/><circle cx="12" cy="12" r="2.6"/></svg></div><h3>Labels</h3><p>3D position, visibility and box per person and frame.</p></div>
<div class="card step r"><span class="n">05</span><div class="ic"><svg viewBox="0 0 24 24"><circle cx="5" cy="6" r="2"/><circle cx="5" cy="18" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="19" cy="6" r="2"/><circle cx="19" cy="18" r="2"/><path d="m7 7 3 4M7 17l3-4M14 11l3-4M14 13l3 4"/></svg></div><h3>Training</h3><p>Pretrained models learn, then get tested on unseen seas.</p></div>
</div></section>

<section class="slide"><p class="eyebrow r">What the simulation contains</p><h2 class="r">Four behaviours, <span class="hi">one sea.</span></h2>
<div class="cols c4" id="tilesC" style="margin-top:44px"></div></section>

<section class="slide"><p class="eyebrow r">The core</p><h2 class="r">Every frame ships with its ground truth.</h2>
<div class="cols c2" style="margin-top:44px">
<div class="frame r"><video data-sync src="media/__CALM__-zoom-clean.mp4" loop muted playsinline></video><span class="tag">What the camera sees</span></div>
<div class="frame r"><video data-sync src="media/__CALM__-zoom-overlay.mp4" loop muted playsinline></video><span class="tag">What the simulation knows</span></div>
</div>
<p class="lead r" style="margin-top:26px;max-width:none;font-size:28px">Close-up of the shore camera. Boxes cover only what is visible above the water. <b style="color:var(--ink)">Zero minutes of manual labelling.</b></p></section>

<section class="slide"><p class="eyebrow r">Live demo</p>
<div style="display:grid;grid-template-columns:1fr 390px;gap:40px;flex:1;min-height:0;align-items:start">
<div class="frame r"><video id="player" loop muted playsinline></video><span class="tag" id="ptag"></span></div>
<div class="r"><h3 style="font-size:44px;letter-spacing:-.03em;line-height:1.05;font-weight:660">Switch and see for yourself.</h3>
<p class="lab">Scene</p><div class="seg" id="ep"></div><p class="lab">View</p><div class="seg" id="view"></div>
<p class="lab">Framing</p><div class="seg" id="zoom" style="flex-direction:row"></div>
<p class="lab">Classes</p><div class="key" id="key"></div></div></div></section>

<section class="slide"><p class="eyebrow r">Three cameras, one position</p><h2 class="r" style="max-width:none">From three cameras to a <span class="hi">lifeguard map.</span></h2>
<div style="display:grid;grid-template-columns:660px 1fr;gap:36px;margin-top:34px;flex:1;min-height:0">
<div class="r" style="display:flex;flex-direction:column;gap:18px"><div class="frame"><video id="mapvideo" src="media/__CALM__-zoom-overlay.mp4" loop muted playsinline></video><span class="tag">Camera view</span></div>
<div class="card" style="padding:20px 26px"><div id="maplist" class="mlist"></div></div></div>
<div class="r" style="display:flex;flex-direction:column;gap:14px;min-height:0"><div class="card" style="padding:0;overflow:hidden;flex:1;min-height:0"><svg id="map" viewBox="0 0 960 560" preserveAspectRatio="xMidYMax slice" style="display:block;width:100%;height:100%"></svg></div>
<p style="font-size:21px;color:var(--ink3);line-height:1.35"><b style="color:var(--ink)" id="mapstat"></b> Positions are triangulated from the three camera images; the simulation's truth is used only to measure the error. Class colours come from the simulation labels.</p></div>
</div></section>

<section class="slide"><p class="eyebrow r">The data factory</p><h2 class="r">Not a dataset. <span class="hi">A machine that builds datasets.</span></h2>
<div class="cols c4" id="tiles"></div>
<div class="cols c3" style="margin-top:26px">
<div class="card r" style="padding:32px 38px"><h3 style="font-size:30px">Reproducible</h3><p>Same seed, identical labels. Every scene can be rebuilt exactly.</p></div>
<div class="card r" style="padding:32px 38px"><h3 style="font-size:30px">Scalable</h3><p>About 11 seconds per frame on a free GPU, in parallel on as many machines as you like.</p></div>
<div class="card r" style="padding:32px 38px"><h3 style="font-size:30px">Clean</h3><p>Fully procedural: no third-party 3D models, no footage of real people, open licences.</p></div>
</div></section>

<section class="slide"><p class="eyebrow r">First results</p><h2 class="r" style="max-width:none">The pilot learns <span class="hi">on seas it has never seen.</span></h2>
<div class="cols" style="grid-template-columns:1.08fr 1fr;align-items:stretch">
<div class="card chart r" style="--lw:330px;padding:34px 44px 18px"><h3>Does it recognise the classes?</h3><p class="d">Macro-F1 on the test split, 0 to 1</p><div class="rows" id="c-models"></div>
<h3 style="margin-top:8px">Heavy seas are harder</h3><p class="d">Macro-F1 of the image model by sea condition</p><div class="rows" id="c-cond"></div></div>
<div class="card chart r" style="padding:34px 44px 18px"><h3>What gets confused?</h3><p class="d">Number of test images · row = truth, column = prediction</p><div class="cm" id="c-cm"></div>
<p style="font-size:20px;margin-top:16px;color:var(--ink3)">__TEST__ test images from episodes that never appeared in training. All values hold inside the simulation only.</p></div>
</div></section>

<section class="slide"><p class="eyebrow r">What we learned</p><h2 class="r">A still image isn't enough. <span class="hi">Motion decides.</span></h2>
<div class="cols c3">
<div class="card r"><div class="big" data-insight="0"></div><div class="bigl">Macro-F1 from a single image per person. Guessing would score <span data-insight="1"></span>.</div><p style="margin-top:24px">Even without time, the image carries a lot of signal.</p></div>
<div class="card r"><div class="big" data-insight="2"></div><div class="bigl">Recall for passive drowning, the weakest class.</div><p style="margin-top:24px">In a single frame, a motionless person looks like a swimmer at rest.</p></div>
<div class="card r now"><div class="big" data-insight="3"></div><div class="bigl">using the exact motion from the simulation.</div><p style="margin-top:24px">The difference lives in the motion over time. That is why a video model comes next.</p></div>
</div></section>

<section class="slide"><p class="eyebrow r">Technology</p><h2 class="r">Built on <span class="hi">open building blocks.</span></h2>
<p class="lead r">No purchased models, no third-party training data: every component is openly licensed and traceable.</p>
<div class="pills r"><span class="pill">Blender __BLENDER__<small>Cycles, headless</small></span><span class="pill">PyTorch</span><span class="pill">ViViT<small>MIT</small></span>
<span class="pill">DINOv2<small>Apache-2.0</small></span><span class="pill">GitHub Actions<small>8 runners in parallel</small></span><span class="pill">Kaggle<small>2× T4 GPU</small></span><span class="pill">ffmpeg</span></div>
<div class="cols c3">
<div class="card r"><h3>Physics apart from rendering</h3><p>The simulation core runs without Blender and is covered by automated tests.</p></div>
<div class="card r"><h3>Three cameras, one truth</h3><p>A synchronised camera cluster on the shore, projection error below 0.001 pixels.</p></div>
<div class="card r"><h3>No cheating in the test</h3><p>Train, validation and test are split by episode. Heavy seas appear only in the test set.</p></div>
</div></section>

<section class="slide"><p class="eyebrow r">Roadmap</p><h2 class="r">From pilot to <span class="hi">a model you can trust.</span></h2>
<p class="lead r">The pilot proves the path. Next come scale, motion, and the comparison with reality.</p>
<div class="cols c3 road">
<div class="card r now"><h3>Today <span class="badge">done</span></h3><ul><li>Pipeline runs end to end</li><li>720p pilot with __EPISODES__ episodes</li><li>Image model as the first benchmark</li><li>Replay dashboard for every scene</li></ul></div>
<div class="card r"><h3>Next</h3><ul><li>Video model (ViViT) on the 720p data</li><li>A much larger dataset on GPU</li><li>More realistic bodies and motion</li></ul></div>
<div class="card r"><h3>Later</h3><ul><li>Fuse several cameras</li><li>Compare with real, consented swimming footage</li><li>Only then: claims about the real world</li></ul></div>
</div></section>

<section class="slide"><p class="eyebrow r">To be honest</p><h2 class="r">What this is. <span class="co">And what it isn't.</span></h2>
<p class="lead r">We say openly where this demo ends. Good numbers inside a simulation are a start, not proof.</p>
<div class="cols c2 road">
<div class="card r yes"><h3>It is</h3><ul><li>A research demo showing that the path works</li><li>A reproducible data source with exact labels</li><li>A test bench for comparing models fairly</li></ul></div>
<div class="card r nope"><h3>It is not</h3><ul><li>A rescue or alarm system</li><li>Evidence of detection on real people</li><li>A large dataset: the pilot is deliberately small and the figures are stylised</li></ul></div>
</div></section>

<section class="slide dark split"><div class="panel"><p class="eyebrow r">Thank you</p>
<div style="margin-top:auto"><h1 class="r">Questions<span class="co">?</span></h1>
<p class="lead r">An ocean built from code. Every scene is live in the replay at <b style="color:var(--sand)">127.0.0.1:8080</b></p></div></div>
<video src="media/__ROUGH__-zoom-clean.mp4" loop muted playsinline></video></section>

</div>
<div id="navb"><button id="prev" aria-label="Back">‹</button><button id="next" aria-label="Next">›</button></div>
<div id="tip"></div>
<script>
const D = __DATA__, still = location.search.includes('still');
if (still) document.documentElement.classList.add('still');
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const el = (t, c, h) => { const e = document.createElement(t); if (c) e.className = c; if (h != null) e.innerHTML = h; return e; };
const fmt = v => v.toFixed(2);
const stage = $('#stage'), slides = $$('.slide');
function fit() { const s = Math.min(innerWidth / 1920, innerHeight / 1080); stage.style.transform = `scale(${s}) translate(-50%,-50%)`; }
addEventListener('resize', fit); fit();
// beach footer: flat waves, logo, slide number
const logo = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="12" cy="12" r="9.5"/><path d="M5 13c2.2-2.6 3.8-2.6 6 0s3.8 2.6 6 0 1.6-1.3 2-.9"/></svg>';
const wave = (a, b) => `<div class="sea"><svg viewBox="0 0 1920 118" preserveAspectRatio="none"><path fill="${a}" d="M0 34C160 6 320 6 480 34S800 62 960 34s320-28 480 0 320 28 480 0v84H0z"/><path fill="${b}" d="M0 62C160 36 320 36 480 62s320 26 480 0 320-26 480 0 320 26 480 0v56H0z"/></svg></div>`;
slides.forEach((s, i) => { s.querySelectorAll('.r').forEach((r, k) => r.style.setProperty('--i', k));
  s.insertAdjacentHTML('beforeend', wave('#1687a0', s.classList.contains('dark') ? '#082736' : '#0c3547'));
  s.append(el('div', 'foot', `${logo}<b>Ocean Drowning Sim</b><span>Research demo · synthetic data</span><i>${String(i + 1).padStart(2, '0')} / ${String(slides.length).padStart(2, '0')}</i>`)); });
// content
D.classes.forEach((c, k) => {
  const t = el('div', 'tile r', `<div class="frame sq"><video src="media/class-${c.key}.mp4" loop muted playsinline></video></div><h3><i class="sw" style="background:${c.color}"></i>${c.label}</h3><p>${c.text}</p>`);
  t.style.setProperty('--i', k + 2); $('#tilesC').append(t);
  $('#key').append(el('span', '', `<i class="sw" style="background:${c.color}"></i>${c.label}`)); });
[[D.counts.episodes, 'episodes, each with its own seed', ''], [D.counts.images, 'rendered 720p frames', ''], [3, 'synchronised cameras per scene', ''], [100, 'of labels generated automatically', '%']]
  .forEach(([v, l, u], k) => { const t = el('div', 'card r', `<div class="big"><span data-count="${v}">${v.toLocaleString('en-US')}</span>${u}</div><div class="bigl">${l}</div>`);
    t.style.setProperty('--i', k + 2); $('#tiles').append(t); });
const byKey = k => D.models.find(m => m.key === k).value;
const ins = [fmt(byKey('image')), fmt(byKey('majority')), fmt(Math.min(...D.recall.map(r => r.value))), fmt(byKey('sim'))];
$$('[data-insight]').forEach(n => n.textContent = ins[+n.dataset.insight]);
// tooltip
const tip = $('#tip');
function hover(node, title, body) {
  node.addEventListener('pointermove', e => { tip.innerHTML = `<b>${title}</b><span>${body}</span>`; tip.style.opacity = 1;
    tip.style.left = Math.min(e.clientX + 14, innerWidth - 340) + 'px'; tip.style.top = (e.clientY + 16) + 'px'; });
  node.addEventListener('pointerleave', () => tip.style.opacity = 0);
}
// bars: one series, one hue; value at the tip; hairline grid
function bars(sel, rows) {
  const root = $(sel), axis = el('div', 'axis');
  [0, .25, .5, .75, 1].forEach(t => { const g = el('span'); g.style.left = `calc(${t} * (100% - 70px))`; axis.append(g);
    const l = el('em', '', fmt(t)); l.style.left = `calc(${t} * (100% - 70px))`; axis.append(l); });
  root.append(axis);
  rows.forEach(r => { const row = el('div', 'row'); row.append(el('div', 'n', r.name));
    const tr = el('div', 'track'), f = el('div', 'fill'); f.dataset.w = `calc(${r.value} * (100% - 70px))`;
    tr.append(f, el('span', 'val', fmt(r.value))); hover(tr, r.name, r.tip || `Value ${fmt(r.value)}`); row.append(tr); root.append(row); });
}
bars('#c-models', D.models); bars('#c-cond', D.conditions);
// confusion matrix: sequential blue on a light surface, near zero recedes into it
const ramp = ['#e4eefb', '#cde2fb', '#b7d3f6', '#9ec5f4', '#6da7ec', '#3987e5', '#256abf', '#184f95', '#0d366b'];
const cm = $('#c-cm'), max = Math.max(...D.cm.flat());
cm.append(el('div')); D.classes.forEach(c => cm.append(el('div', 'h', c.label)));
D.cm.forEach((row, i) => { cm.append(el('div', 'rr', D.classes[i].label));
  row.forEach((n, j) => { const k = Math.round(n / max * (ramp.length - 1)), c = el('div', 'c', n);
    c.style.background = n ? ramp[k] : 'transparent'; c.style.boxShadow = n ? '' : 'inset 0 0 0 1px var(--grid)'; c.style.color = k >= 5 ? '#ffffff' : '#0b0b0b';
    hover(c, `${n} of ${row.reduce((a, b) => a + b)} images`, `Truth: ${D.classes[i].label}<br>Prediction: ${D.classes[j].label}`); cm.append(c); }); });
// demo switcher
let ep = D.episodes[0].id, view = 'overlay', zoom = 'zoom';
const views = [['clean', 'Camera image'], ['overlay', 'Ground truth'], ['degraded', 'Poor camera']];
function seg(root, items, get, set) {
  items.forEach(([id, label]) => { const b = el('button', '', label); b.dataset.id = id; b.onclick = () => { set(id); paint(true); }; root.append(b); });
  return () => root.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', b.dataset.id === get()));
}
const s1 = seg($('#ep'), D.episodes.map(e => [e.id, e.label]), () => ep, v => ep = v), s2 = seg($('#view'), views, () => view, v => view = v),
  s3 = seg($('#zoom'), [['zoom', 'Close-up'], ['full', 'Full frame']], () => zoom, v => zoom = v);
function paint(play) { s1(); s2(); s3(); const p = $('#player'); p.src = `media/${ep}-${zoom === 'zoom' ? 'zoom-' : ''}${view}.mp4`;
  $('#ptag').textContent = views.find(v => v[0] === view)[1]; if (play) p.play().catch(() => {}); }
paint(false);
// lifeguard map: top view from the triangulated positions, in step with the video
const M = D.map, MW = 960, MH = 560, camY = M.cams[1][1], S = (MH - 76) / 20.5;
const mx = x => MW / 2 + x * S, my = y => MH - 46 - (y - camY) * S;
const colorOf = k => D.classes.find(c => c.key === k), last = {};
function drawMap(n) {
  const f = M.frames[Math.max(0, Math.min(M.frames.length - 1, n))], cx = mx(M.cams[1][0]), cy = my(camY), half = M.fov / 2 * Math.PI / 180;
  let g = `<rect width="${MW}" height="${MH}" fill="#cfe7ea"/>`;
  [5, 10, 15, 20].forEach(r => { g += `<circle cx="${cx}" cy="${cy}" r="${r * S}" fill="none" stroke="#9cc6ce" stroke-width="1.5"/>` +
    `<text x="${cx + 8}" y="${cy - r * S - 7}" font-size="17" fill="#4d7a86">${r} m</text>`; });
  [-1, 1].forEach(sg => g += `<line x1="${cx}" y1="${cy}" x2="${cx + sg * Math.sin(half) * 24 * S}" y2="${cy - Math.cos(half) * 24 * S}" stroke="#0c3547" stroke-width="1.5" stroke-dasharray="6 7" opacity=".55"/>`);
  g += `<path d="M0 ${cy - 22}C120 ${cy - 34} 240 ${cy - 10} 360 ${cy - 22}S600 ${cy - 34} 720 ${cy - 22}s160 12 240 0V${MH}H0z" fill="#eadfc8"/>`;
  M.cams.forEach(c => g += `<rect x="${mx(c[0]) - 7}" y="${cy - 7}" width="14" height="14" rx="3" fill="#0c3547"/>`);
  g += `<text x="${cx}" y="${cy + 30}" font-size="18" fill="#0c3547" text-anchor="middle" font-weight="600">3 cameras · ${M.baseline} m apart · shore</text>` +
    `<text x="22" y="32" font-size="18" fill="#4d7a86" font-weight="600" letter-spacing="2">OPEN SEA</text>`;
  let list = '';
  f.forEach((q, i) => { const c = colorOf(q.k), seen = !!q.e; if (seen) (last[i] = last[i] || []).push(q.e), last[i].length > M.frames.length && last[i].shift();
    const trail = last[i] || [], pos = seen ? q.e : trail[trail.length - 1];
    if (trail.length > 1) g += `<polyline points="${trail.map(t => mx(t[0]) + ',' + my(t[1])).join(' ')}" fill="none" stroke="#0c3547" stroke-width="2" opacity=".35"/>`;
    if (pos) g += (seen ? '' : `<circle cx="${mx(pos[0])}" cy="${my(pos[1])}" r="22" fill="none" stroke="#e4572e" stroke-width="3" stroke-dasharray="5 5"/>`) +
      `<circle cx="${mx(pos[0])}" cy="${my(pos[1])}" r="14" fill="${c.color}" stroke="#0c3547" stroke-width="2.5" opacity="${seen ? 1 : .45}"/>` +
      `<text x="${mx(pos[0])}" y="${my(pos[1]) + 6}" font-size="16" font-weight="700" fill="#0c3547" text-anchor="middle">${i + 1}</text>`;
    list += `<div class="${seen ? '' : 'lost'}"><b style="background:${c.color}">${i + 1}</b>${c.label}<span>${seen ? q.r.toFixed(1) + ' m · ' + Math.abs(q.b).toFixed(0) + '° ' + (q.b < 0 ? 'left' : 'right') : 'not visible · last seen marked'}</span></div>`; });
  $('#map').innerHTML = g; $('#maplist').innerHTML = list;
}
$('#mapstat').textContent = `Median position error ${Math.round(M.summary.median_error_xy_m * 100)} cm, ${Math.round(M.summary.coverage * 100)}% of moments located.`;
let mapFrame = -1;
if (still) for (let i = 0; i <= 9; i++) drawMap(i);
(function loop() { if (still) return; const v = $('#mapvideo'), n = Math.floor(v.currentTime * M.fps);
  if (n !== mapFrame) { if (n < mapFrame) Object.keys(last).forEach(k => delete last[k]); mapFrame = n; drawMap(n); }
  if (!still) requestAnimationFrame(loop); })();
// count-up
function count(node) { const to = +node.dataset.count, t0 = performance.now(), d = 1300;
  if (still) { node.textContent = to.toLocaleString('en-US'); return; }
  (function tick(t) { const k = Math.min(1, (t - t0) / d), e = 1 - Math.pow(1 - k, 4); node.textContent = Math.round(to * e).toLocaleString('en-US'); if (k < 1) requestAnimationFrame(tick); })(t0); }
// navigation
let cur = -1;
function go(n) {
  n = Math.max(0, Math.min(slides.length - 1, n)); if (n === cur) return;
  slides.forEach((s, i) => { s.classList.toggle('active', i === n);
    s.querySelectorAll('video').forEach(v => { if (i === n) { if (v.dataset.sync != null) v.currentTime = 0; v.play().catch(() => {}); } else v.pause(); }); });
  const s = slides[n]; s.querySelectorAll('[data-count]').forEach(count);
  $$('.fill').forEach(f => f.style.width = '0'); requestAnimationFrame(() => requestAnimationFrame(() => s.querySelectorAll('.fill').forEach(f => f.style.width = f.dataset.w)));
  cur = n; $('#bar').style.width = ((n + 1) / slides.length * 100) + '%'; history.replaceState(null, '', location.search + '#' + (n + 1));
}
addEventListener('keydown', e => {
  if (e.target.closest && e.target.closest('button') && e.key === ' ') return;
  if (['ArrowRight', 'PageDown', ' ', 'Enter'].includes(e.key)) { e.preventDefault(); go(cur + 1); }
  else if (['ArrowLeft', 'PageUp', 'Backspace'].includes(e.key)) { e.preventDefault(); go(cur - 1); }
  else if (e.key === 'Home') go(0); else if (e.key === 'End') go(slides.length - 1);
  else if (e.key.toLowerCase() === 'f') (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen());
});
$('#next').onclick = () => go(cur + 1); $('#prev').onclick = () => go(cur - 1);
let tx = null; addEventListener('touchstart', e => tx = e.touches[0].clientX); addEventListener('touchend', e => { if (tx == null) return;
  const dx = e.changedTouches[0].clientX - tx; if (Math.abs(dx) > 60) go(cur + (dx < 0 ? 1 : -1)); tx = null; });
addEventListener('hashchange', () => go((parseInt(location.hash.slice(1)) || 1) - 1));
go((parseInt(location.hash.slice(1)) || 1) - 1);
</script></body></html>
'''


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pilot', type=Path, help='pilot folder with dataset/ and baselines.json')
    p.add_argument('--auto-teachable', type=Path)
    p.add_argument('--output', type=Path)
    p.add_argument('--closeups', type=Path, help='folder with <episode>/frames/C-M from blender_episode.py --closeup')
    p.add_argument('--regions', action='store_true', help='only print the close-up regions for --calm/--rough')
    p.add_argument('--calm', default='ep-00000201')
    p.add_argument('--rough', default='ep-00000203')
    a = p.parse_args()
    if a.regions:
        for eid in (a.calm, a.rough):
            rows = [json.loads(line) for line in (a.pilot/'dataset/episodes'/eid/'labels.jsonl').read_text(encoding='utf-8').splitlines()]
            print(eid, ','.join(map(str, region(rows))))
        return
    if not a.auto_teachable or not a.output:
        p.error('--auto-teachable and --output are required')
    data, meta, _ = collect(a.pilot, a.auto_teachable, a.output, a.calm, a.rough)
    media = a.output/'media'
    shutil.copy(ROOT/'src/ocean_sim/ui/fonts/InterVariable.woff2', media/'InterVariable.woff2')
    sources = {}
    with TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        for eid in (a.calm, a.rough):
            images, rows, box, fps, sources[eid] = closeups(a.pilot, eid, media, a.closeups, tmp)
            if eid == a.calm:
                class_tiles(images, rows, box, fps, media, tmp)
    for c in data['classes']:
        c['label'], c['color'], c['text'] = CLASSES[c['key']]
    for m in data['models']:
        m['name'], m['tip'] = MODELS[m['key']]
    for c in data['conditions']:
        c['name'] = CONDITIONS[c['key']]
    for r in data['recall']:
        r['name'] = CLASSES[r['key']][0]
    located = episode_map(a.pilot/'dataset/episodes'/a.calm)
    data['map'] = {'fps': located['fps'], 'fov': located['fov_degrees'], 'baseline': located['baseline_m'], 'summary': located['summary'],
                   'cams': [located['cameras'][n]['center'][:2] for n in ('C-L', 'C-M', 'C-R')],
                   'frames': [[{'k': q['label'], 'e': q['xyz_m'][:2] if q['status'] == 'ok' else None, 'r': q.get('range_m'), 'b': q.get('bearing_deg')}
                               for q in f['people']] for f in located['frames']]}
    waves = {e['id']: e['label'].split('(')[1].rstrip(')').replace(',', '.') for e in data['episodes']}
    data['episodes'] = [{'id': a.calm, 'label': f'Light sea ({waves[a.calm]})'}, {'id': a.rough, 'label': f'Heavy sea ({waves[a.rough]})'}]
    html = (DECK.replace('__DATA__', json.dumps(data, ensure_ascii=False)).replace('__BLENDER__', meta['blender'].replace(' LTS', ''))
            .replace('__CALM__', a.calm).replace('__ROUGH__', a.rough).replace('__TEST__', str(data['counts']['test_images']))
            .replace('__EPISODES__', str(data['counts']['episodes'])))
    (a.output/'index.html').write_text(html, encoding='utf-8')
    print(a.output/'index.html', sources)


if __name__ == '__main__':
    main()
