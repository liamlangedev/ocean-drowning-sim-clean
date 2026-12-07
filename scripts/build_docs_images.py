"""Belege und Schaubilder für die README — aus den gespeicherten Läufen, ohne Modell und Blender.

Erzeugt nach `docs/img/`:
  hero.jpg            drei Kameras einer Szene, mit Referenz- und Detektionsboxen
  scenes.jpg          Kontaktbogen sechs verschiedener Szenen mit Recall
  zoom.jpg            Übersicht und Ausschnitt derselben Figur
  triangulation.svg   Draufsicht: Kameras, Sichtkegel, Strahlen, geschätzte und wahre Position
  timeline.svg        Detektionen, bestätigte Spuren und Triangulationen über 16 Zeitpunkte
  pipeline.svg        Verarbeitungskette
  envelope.svg        Recall über ROI-Größe
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / 'docs' / 'img'
ROOT = Path('outputs/quality-v4/m2-autonomous')

BRAND = (14, 90, 84)
ACCENT = (194, 65, 12)
INK = '#14211f'
MUTED = '#5d6d66'
SURFACE = '#ffffff'
BORDER = '#d6dbd3'
SOFT = '#e2efec'
BRAND_HEX = '#0e5a54'
ACCENT_HEX = '#c2410c'
FONT = 'Inter, system-ui, sans-serif'


def result_path(series: str, scene: str) -> Path | None:
    candidate = ROOT / series / scene / 'tile-256.json'
    return candidate if candidate.is_file() else None


def episode_path(scene: str) -> Path | None:
    for name in ('review-set-v1', 'review-set-v2', 'envelope-c1', 'steep-c1'):
        candidate = ROOT / name / scene
        if (candidate / 'labels.jsonl').is_file():
            return candidate
    return None


def load(scene: str) -> tuple[Path, list[dict], list[dict], Path | None] | None:
    for series in ('review-v2-inference', 'review-inference-v2'):
        result = result_path(series, scene)
        episode = episode_path(scene)
        if not result or not episode:
            continue
        frames = json.loads(result.read_text(encoding='utf-8'))['frames']
        labels = [json.loads(line) for line in (episode / 'labels.jsonl').read_text(encoding='utf-8').splitlines()
                  if line.strip()]
        runtime = ROOT / series / scene / 'runtime' / 'runtime.json'
        return episode, frames, labels, (runtime if runtime.is_file() else None)
    return None


def load_font(size: int):
    for candidate in ('/usr/share/fonts/truetype/inter/Inter-Regular.ttf',
                      '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        if Path(candidate).is_file():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def draw_boxes(image: Image.Image, frame: dict, label_row: dict, camera: str) -> Image.Image:
    draw = ImageDraw.Draw(image)
    for actor in label_row['actors']:
        view = actor['views'].get(camera, {})
        box = view.get('bbox_xyxy_px')
        if view.get('visible') and box:
            draw.rectangle(box, outline=BRAND, width=2)
    for x1, y1, x2, y2, _score in frame['detections'].get(camera, []):
        draw.rectangle([x1, y1, x2, y2], outline=ACCENT, width=2)
    return image


def best_frame(frames: list[dict], camera: str) -> int:
    scored = []
    for frame in frames:
        triangulated = sum(1 for entry in frame['world'] if len(entry['position'].get('views', [])) >= 2)
        hits = sum(1 for box in frame['detections'].get(camera, []) if box[4] >= 0.5)
        scored.append((triangulated, hits, frame['index']))
    return max(scored)[2]


def camera_strip(scene: str, tile: tuple[int, int], destination: Path) -> Path | None:
    """Drei Kameras derselben Szene, ganze Wasserbänder, die Figur mit Ring markiert."""
    loaded = load(scene)
    if not loaded:
        return None
    episode, frames, labels, _ = loaded
    index = best_frame(frames, 'C-M')
    frame = frames[index]
    tiles = []
    for camera in ('C-L', 'C-M', 'C-R'):
        source = episode / 'frames' / camera / f'{index:06d}.png'
        if not source.is_file():
            continue
        image = draw_boxes(Image.open(source).convert('RGB'), frame, labels[index], camera)
        ratio = min(tile[0] / image.width, tile[1] / image.height)
        image = image.resize((max(1, round(image.width * ratio)), max(1, round(image.height * ratio))),
                             Image.Resampling.LANCZOS)
        band = Image.new('RGB', tile, (18, 26, 25))
        offset_x = (tile[0] - image.width) // 2
        offset_y = (tile[1] - image.height) // 2
        band.paste(image, (offset_x, offset_y))
        draw = ImageDraw.Draw(band)
        for actor in labels[index]['actors']:
            box = actor['views'].get(camera, {}).get('bbox_xyxy_px')
            if not actor['views'].get(camera, {}).get('visible') or not box:
                continue
            centre_x = offset_x + (box[0] + box[2]) / 2 * ratio
            centre_y = offset_y + (box[1] + box[3]) / 2 * ratio
            draw.ellipse([centre_x - 9, centre_y - 9, centre_x + 9, centre_y + 9], outline=(255, 214, 120), width=1)
        draw.rectangle([0, 0, 62, 22], fill=(18, 26, 25))
        draw.text((8, 5), camera, fill=(236, 241, 236), font=load_font(13))
        tiles.append(band)
    if len(tiles) < 2:
        return None
    sheet = Image.new('RGB', (len(tiles) * tile[0] + (len(tiles) - 1) * 6, tile[1]), (18, 26, 25))
    for position, image in enumerate(tiles):
        sheet.paste(image, (position * (tile[0] + 6), 0))
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination, quality=86, optimize=True)
    return destination


def contact_sheet(entries: list[tuple[str, str]], tile: tuple[int, int], columns: int, destination: Path) -> Path | None:
    tiles = []
    for scene, caption in entries:
        loaded = load(scene)
        if not loaded:
            continue
        episode, frames, labels, _ = loaded
        index = best_frame(frames, 'C-M')
        source = episode / 'frames' / 'C-M' / f'{index:06d}.png'
        if not source.is_file():
            continue
        image = draw_boxes(Image.open(source).convert('RGB'), frames[index], labels[index], 'C-M')
        ratio = min(tile[0] / image.width, (tile[1] - 26) / image.height)
        image = image.resize((max(1, round(image.width * ratio)), max(1, round(image.height * ratio))),
                             Image.Resampling.LANCZOS)
        canvas = Image.new('RGB', tile, (24, 34, 32))
        canvas.paste(image, ((tile[0] - image.width) // 2, (tile[1] - 26 - image.height) // 2))
        draw = ImageDraw.Draw(canvas)
        draw.rectangle([0, tile[1] - 26, tile[0], tile[1]], fill=(24, 34, 32))
        draw.text((8, tile[1] - 21), caption, fill=(235, 240, 236), font=load_font(13))
        tiles.append(canvas)
    if not tiles:
        return None
    rows = -(-len(tiles) // columns)
    sheet = Image.new('RGB', (columns * tile[0] + (columns - 1) * 6, rows * tile[1] + (rows - 1) * 6), (24, 34, 32))
    for position, image in enumerate(tiles):
        sheet.paste(image, ((position % columns) * (tile[0] + 6), (position // columns) * (tile[1] + 6)))
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination, quality=84, optimize=True)
    return destination


def zoom_pair(scene: str, destination: Path) -> Path | None:
    loaded = load(scene)
    if not loaded:
        return None
    episode, frames, labels, _ = loaded
    index = best_frame(frames, 'C-M')
    frame = frames[index]
    source = episode / 'frames' / 'C-M' / f'{index:06d}.png'
    image = draw_boxes(Image.open(source).convert('RGB'), frame, labels[index], 'C-M')
    reference = [a['views']['C-M']['bbox_xyxy_px'] for a in labels[index]['actors']
                 if a['views'].get('C-M', {}).get('visible')]
    if not reference:
        return None
    x0 = min(box[0] for box in reference)
    y0 = min(box[1] for box in reference)
    x1 = max(box[2] for box in reference)
    y1 = max(box[3] for box in reference)
    pad = max(28, int(0.7 * max(x1 - x0, y1 - y0)))
    crop = image.crop((max(0, int(x0 - pad)), max(0, int(y0 - pad)),
                       min(image.width, int(x1 + pad)), min(image.height, int(y1 + pad))))
    width = 900
    ratio = width / image.width
    overview = image.resize((width, round(image.height * ratio)), Image.Resampling.LANCZOS)
    ratio_z = width / crop.width
    zoom = crop.resize((width, round(crop.height * ratio_z)), Image.Resampling.LANCZOS)
    sheet = Image.new('RGB', (width, overview.height + zoom.height + 56), 'white')
    draw = ImageDraw.Draw(sheet)
    draw.text((4, 4), 'Übersicht — Wasserband einer Kamera', fill=INK, font=load_font(14))
    sheet.paste(overview, (0, 24))
    top = 24 + overview.height + 12
    draw.text((4, top), 'Ausschnitt um die Referenz, 4-fach — grün Referenz, orange Detektion', fill=INK, font=load_font(14))
    sheet.paste(zoom, (0, top + 20))
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination, quality=88, optimize=True)
    return destination


def _triangulations(frames: list[dict], labels: list[dict]) -> list[dict]:
    """Alle Positionen mit mindestens zwei Ansichten, jeweils mit Referenz und Abweichung."""
    observations = []
    for frame in frames:
        truth = [(a['world_xyz_gt'][0], a['world_xyz_gt'][1], a['actor_id']) for a in labels[frame['index']]['actors']]
        if not truth:
            continue
        for entry in frame['world']:
            views = entry['position'].get('views', [])
            if len(views) < 2:
                continue
            xyz = entry['position']['xyz_m']
            match = min(truth, key=lambda t: math.hypot(t[0] - xyz[0], t[1] - xyz[1]))
            observations.append({'xyz': xyz, 'views': list(views), 'index': frame['index'],
                                 'truth': match,
                                 'error': math.hypot(xyz[0] - match[0], xyz[1] - match[1])})
    return observations


def triangulation_svg(scene: str, destination: Path) -> Path | None:
    loaded = load(scene)
    if not loaded:
        return None
    _, frames, labels, runtime = loaded
    if runtime is None:
        return None
    cameras = json.loads(runtime.read_text(encoding='utf-8'))['cameras']
    observations = _triangulations(frames, labels)
    if not observations:
        return None
    groups: dict[str, list[dict]] = {}
    for item in observations:
        groups.setdefault(item['truth'][2], []).append(item)
    actor = max(groups, key=lambda key: len(groups[key]))
    series = groups[actor]
    errors = sorted(item['error'] for item in series)
    median = errors[len(errors) // 2]
    p90 = errors[min(len(errors) - 1, int(0.9 * len(errors)))]
    xs = [item['xyz'][0] for item in series] + [item['truth'][0] for item in series]
    ys = [item['xyz'][1] for item in series] + [item['truth'][1] for item in series]
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    width, height = 760, 380
    margin, top, rail = 56, 78, 66
    scale = min((width - 2 * margin) / max(max(xs) - min(xs), 0.2),
                (height - top - rail) / max(max(ys) - min(ys), 0.2))

    def project(x: float, y: float) -> tuple[float, float]:
        return (width / 2 + (x - cx) * scale, top + (height - top - rail) / 2 - (y - cy) * scale)

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
             f'role="img" aria-label="Draufsicht: triangulierte Positionen einer Figur gegen die Referenz">',
             f'<rect width="{width}" height="{height}" fill="{SURFACE}"/>',
             f'<text x="{margin}" y="26" font-family="{FONT}" font-size="13" fill="{INK}">'
             f'Figur {actor} · {len(series)} Triangulationen · {scene}</text>',
             f'<text x="{margin}" y="45" font-family="{FONT}" font-size="12" fill="{MUTED}">'
             f'Median {median:.2f} m Abweichung zur Referenz · 90 % unter {p90:.2f} m</text>']
    for item in series:
        ex, ey = project(item['xyz'][0], item['xyz'][1])
        gx, gy = project(item['truth'][0], item['truth'][1])
        parts.append(f'<line x1="{ex:.1f}" y1="{ey:.1f}" x2="{gx:.1f}" y2="{gy:.1f}" stroke="{BORDER}" stroke-width="1"/>')
    for item in series:
        gx, gy = project(item['truth'][0], item['truth'][1])
        parts.append(f'<path d="M {gx - 5:.1f} {gy:.1f} h 10 M {gx:.1f} {gy - 5:.1f} v 10" stroke="{BRAND_HEX}" '
                     f'stroke-width="1.5" opacity="0.8"/>')
    for item in series:
        ex, ey = project(item['xyz'][0], item['xyz'][1])
        parts.append(f'<circle cx="{ex:.1f}" cy="{ey:.1f}" r="4.4" fill="{ACCENT_HEX}" opacity="0.85"/>')
    rail_y = height - rail / 2
    parts.append(f'<line x1="{margin}" y1="{rail_y}" x2="{width - margin}" y2="{rail_y}" stroke="{BORDER}"/>')
    for index, (name, camera) in enumerate(cameras.items()):
        x = width / 2 + (index - 1) * 190
        parts.append(f'<line x1="{x:.1f}" y1="{rail_y - 6:.1f}" x2="{width/2:.1f}" y2="{rail_y - 46:.1f}" '
                     f'stroke="{BORDER}" stroke-dasharray="3 6"/>')
        parts.append(f'<circle cx="{x:.1f}" cy="{rail_y:.1f}" r="6" fill="{INK}"/>')
        parts.append(f'<text x="{x:.1f}" y="{height - 12}" text-anchor="middle" font-family="{FONT}" font-size="11" '
                     f'fill="{INK}">{name}</text>')
    bar = scale * 0.5
    parts.append(f'<line x1="{margin}" y1="{rail_y - 26:.1f}" x2="{margin + bar:.1f}" y2="{rail_y - 26:.1f}" '
                 f'stroke="{MUTED}" stroke-width="2"/>')
    parts.append(f'<text x="{margin + bar / 2:.1f}" y="{rail_y - 32:.1f}" text-anchor="middle" font-family="{FONT}" '
                 f'font-size="11" fill="{MUTED}">0,5 m</text>')
    parts.append(f'<circle cx="{width - margin - 118:.1f}" cy="66" r="4" fill="{ACCENT_HEX}"/>')
    parts.append(f'<text x="{width - margin - 108:.1f}" y="70" font-family="{FONT}" font-size="11" '
                 f'fill="{MUTED}">berechnet</text>')
    parts.append(f'<path d="M {width - margin - 40:.1f} 66 h 8 M {width - margin - 36:.1f} 62 v 8" '
                 f'stroke="{BRAND_HEX}" stroke-width="1.5"/>')
    parts.append(f'<text x="{width - margin - 24:.1f}" y="70" font-family="{FONT}" font-size="11" '
                 f'fill="{MUTED}">Referenz</text>')
    parts.append(f'<text x="{width - margin}" y="{rail_y - 10:.1f}" text-anchor="end" font-family="{FONT}" '
                 f'font-size="10" fill="{MUTED}">Kameras, schematisch</text>')
    parts.append('</svg>')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text('\n'.join(parts), encoding='utf-8')
    return destination


def timeline_svg(scene: str, destination: Path) -> Path | None:
    loaded = load(scene)
    if not loaded:
        return None
    _, frames, _, _ = loaded
    detections = [sum(1 for boxes in frame['detections'].values() for box in boxes if box[4] >= 0.5) for frame in frames]
    confirmed = [sum(1 for boxes in frame['tracks'].values() for track in boxes if track.get('state') == 'confirmed')
                 for frame in frames]
    triangulated = [any(len(entry['position'].get('views', [])) >= 2 for entry in frame['world']) for frame in frames]
    maximum = max(detections + confirmed + [1])
    width, height = 760, 280
    left, right, top, bottom = 52, 18, 62, 58
    plot_h = height - top - bottom
    step = (width - left - right) / len(frames)
    slot = step * 0.62
    bar = slot / 2 - 1.5

    def height_for(value: int) -> float:
        return value / maximum * plot_h

    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
             f'role="img" aria-label="Detektionen, bestätigte Spuren und Triangulation je Zeitpunkt">',
             f'<rect width="{width}" height="{height}" fill="{SURFACE}"/>',
             f'<text x="{left}" y="26" font-family="{FONT}" font-size="13" fill="{INK}">{scene} · 16 Zeitpunkte</text>',
             f'<text x="{left}" y="44" font-family="{FONT}" font-size="11" fill="{MUTED}">'
             f'Detektionen ≥ 0,50 (orange) und bestätigte Spuren (grün) je Zeitpunkt, alle Kameras zusammen</text>']
    for tick in range(0, maximum + 1):
        y = top + plot_h - height_for(tick)
        parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" '
                     f'stroke="{BORDER}" stroke-dasharray="2 4" opacity="0.7"/>')
        parts.append(f'<text x="{left - 8}" y="{y + 4:.1f}" text-anchor="end" font-family="{FONT}" font-size="10" '
                     f'fill="{MUTED}">{tick}</text>')
    for index in range(len(frames)):
        x = left + index * step + (step - slot) / 2
        base = top + plot_h
        parts.append(f'<rect x="{x:.1f}" y="{base - height_for(detections[index]):.1f}" width="{bar:.1f}" '
                     f'height="{height_for(detections[index]):.1f}" fill="{ACCENT_HEX}" opacity="0.55"/>')
        parts.append(f'<rect x="{x + bar + 3:.1f}" y="{base - height_for(confirmed[index]):.1f}" width="{bar:.1f}" '
                     f'height="{height_for(confirmed[index]):.1f}" fill="{BRAND_HEX}" opacity="0.8"/>')
        if triangulated[index]:
            parts.append(f'<circle cx="{x + slot / 2:.1f}" cy="{base + 14}" r="3.6" fill="{BRAND_HEX}"/>')
    parts.append(f'<line x1="{left}" y1="{top + plot_h}" x2="{width - right}" y2="{top + plot_h}" stroke="{BORDER}"/>')
    legend_y = height - 18
    parts.append(f'<rect x="{left}" y="{legend_y - 8}" width="12" height="8" fill="{ACCENT_HEX}" opacity="0.55"/>')
    parts.append(f'<text x="{left + 18}" y="{legend_y - 1}" font-family="{FONT}" font-size="11" fill="{MUTED}">'
                 f'Detektionen</text>')
    parts.append(f'<rect x="{left + 96}" y="{legend_y - 8}" width="12" height="8" fill="{BRAND_HEX}" opacity="0.8"/>')
    parts.append(f'<text x="{left + 114}" y="{legend_y - 1}" font-family="{FONT}" font-size="11" fill="{MUTED}">'
                 f'bestätigte Spuren</text>')
    parts.append(f'<circle cx="{left + 230}" cy="{legend_y - 4}" r="3.6" fill="{BRAND_HEX}"/>')
    parts.append(f'<text x="{left + 240}" y="{legend_y - 1}" font-family="{FONT}" font-size="11" fill="{MUTED}">'
                 f'Position trianguliert</text>')
    parts.append(f'<text x="{width - right}" y="{legend_y - 1}" text-anchor="end" font-family="{FONT}" font-size="10" '
                 f'fill="{MUTED}">8 fps · 2 s</text>')
    parts.append('</svg>')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text('\n'.join(parts), encoding='utf-8')
    return destination


def pipeline_svg(destination: Path) -> Path:
    stages = [('Szenen', 'Blender, 3 kalibrierte\nKameras, Labels'),
              ('Detektion', 'YOLOX-S, 256-px-\nAusschnitte'),
              ('Spur', 'pro Kamera,\nBestätigung'),
              ('Zuordnung', 'dieselbe Person\nüber Kameras'),
              ('Position', 'Triangulation,\nsonst Wasser-Ebene'),
              ('Zustand', 'Klassifikator auf\nAusschnitten'),
              ('Hinweis', 'Ort, Bild, Verlauf\nfür den Menschen')]
    width, height = 1160, 216
    box_w, box_h, gap = 148, 104, 22
    left = (width - (len(stages) * box_w + (len(stages) - 1) * gap)) // 2
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
             f'role="img" aria-label="Verarbeitungskette: Szenen, Detektion, Spur, Zuordnung, Position, Zustand, Hinweis">',
             f'<rect width="{width}" height="{height}" fill="{SURFACE}"/>']
    for index, (title, detail) in enumerate(stages):
        x = left + index * (box_w + gap)
        y = 70
        parts.append(f'<rect x="{x}" y="{y}" width="{box_w}" height="{box_h}" rx="10" '
                     f'fill="{"#e2efec" if index in (4, 6) else "#f0f1ec"}" stroke="{BORDER}"/>')
        parts.append(f'<text x="{x + box_w/2}" y="{y + 26}" text-anchor="middle" font-family="{FONT}" '
                     f'font-size="15" font-weight="600" fill="{INK}">{title}</text>')
        for line_index, line in enumerate(detail.split('\n')):
            parts.append(f'<text x="{x + box_w/2}" y="{y + 48 + line_index * 16}" text-anchor="middle" '
                         f'font-family="{FONT}" font-size="12" fill="{MUTED}">{line}</text>')
        if index < len(stages) - 1:
            ax = x + box_w + 4
            parts.append(f'<path d="M {ax} {y + box_h/2} l 12 0" stroke="{MUTED}" stroke-width="2"/>'
                         f'<path d="M {ax + 12} {y + box_h/2} l -6 -4 l 0 8 z" fill="{MUTED}"/>')
    parts.append(f'<text x="{width/2}" y="30" text-anchor="middle" font-family="{FONT}" '
                 f'font-size="13" fill="{MUTED}">Detektion und Spur brauchen eine Kamera · Zuordnung und '
                 f'Triangulation mindestens zwei · die Anwendung nutzt drei</text>')
    parts.append('</svg>')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text('\n'.join(parts), encoding='utf-8')
    return destination


def envelope_svg(destination: Path) -> Path | None:
    points = []
    for score in sorted((ROOT / 'envelope-c1').glob('*/score.json')):
        try:
            roi = float(score.parent.name.split('-')[1].replace('p', '.'))
        except (IndexError, ValueError):
            continue
        report = json.loads(score.read_text(encoding='utf-8'))['reports'][0]
        points.append((roi, report['detection']['0.3']['at_010']['recall']))
    if not points:
        return None
    points.sort()
    width, height, pad = 720, 260, 44
    step = (width - 2 * pad) / max(1, len(points) - 1)
    xy = [(pad + i * step, height - pad - value * (height - 2 * pad)) for i, (_, value) in enumerate(points)]
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
             f'role="img" aria-label="Recall über ROI-Größe bei einem Schwimmer">',
             f'<rect width="{width}" height="{height}" fill="{SURFACE}"/>',
             f'<line x1="{pad}" y1="{height-pad}" x2="{width-pad}" y2="{height-pad}" stroke="{BORDER}"/>',
             f'<line x1="{pad}" y1="{pad}" x2="{pad}" y2="{height-pad}" stroke="{BORDER}"/>']
    for fraction in (0, 0.25, 0.5):
        y = height - pad - fraction * (height - 2 * pad)
        parts.append(f'<line x1="{pad}" y1="{y:.1f}" x2="{width-pad}" y2="{y:.1f}" stroke="{BORDER}" stroke-dasharray="2 4"/>')
        parts.append(f'<text x="{pad-8}" y="{y+4:.1f}" text-anchor="end" font-family="{FONT}" font-size="11" '
                     f'fill="{MUTED}">{int(fraction*100)} %</text>')
    parts.append('<polyline points="' + ' '.join(f'{x:.1f},{y:.1f}' for x, y in xy) + f'" fill="none" stroke="{ACCENT_HEX}" stroke-width="2"/>')
    for (roi, _), (x, y) in zip(points, xy):
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{ACCENT_HEX}"/>')
        parts.append(f'<text x="{x:.1f}" y="{height-pad+18}" text-anchor="middle" font-family="{FONT}" '
                     f'font-size="11" fill="{MUTED}">{roi:.1f} m</text>')
    parts.append(f'<text x="{width/2}" y="{height-8}" text-anchor="middle" font-family="{FONT}" font-size="12" '
                 f'fill="{MUTED}">ROI-Größe — die sichtbare Silhouette bleibt bei 8 px, der Recall steigt nicht</text>')
    parts.append('</svg>')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text('\n'.join(parts), encoding='utf-8')
    return destination


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    print(camera_strip('flat-calm-solo', (420, 150), OUT / 'hero.jpg'))
    print(contact_sheet([
        ('flat-calm-solo', 'flat-calm-solo · 100 % Recall'),
        ('three-close', 'three-close · 60 % · drei Figuren dicht'),
        ('calm-pair-wide', 'calm-pair-wide · 49 % · Paar, ruhige See'),
        ('mixed-rough-water', 'mixed-rough-water · 29 % · Welle 0,35'),
        ('backlight-pair', 'backlight-pair · 6 % · Gegenlicht'),
        ('swimming-varied', 'swimming-varied · 0 % · nur Kopf im Wasser'),
    ], (600, 216), 2, OUT / 'scenes.jpg'))
    print(zoom_pair('close-pair-mixed', OUT / 'zoom.jpg'))
    print(triangulation_svg('mixed-high-res', OUT / 'triangulation.svg'))
    print(timeline_svg('mixed-high-res', OUT / 'timeline.svg'))
    print(pipeline_svg(OUT / 'pipeline.svg'))
    print(envelope_svg(OUT / 'envelope.svg'))


if __name__ == '__main__':
    main()