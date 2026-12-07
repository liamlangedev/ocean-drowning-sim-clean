"""Belege für die README: Kontaktstreifen, Detektionsausschnitte und zwei Schemata.

Liest die gebaute Review-Galerie (`frames/`, `score.json`) und schreibt kompakte
JPEG/PNG-Dateien nach `docs/img/`. Kein Modell, kein Blender, kein Netzwerk.
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / 'docs' / 'img'
GALLERY = Path('outputs/quality-v4/m2-autonomous/review-gallery')
SCORES = Path('outputs/quality-v4/m2-autonomous')

BRAND = '#0e5a54'
ACCENT = '#c2410c'
INK = '#14211f'
MUTED = '#5d6d66'
SURFACE = '#ffffff'
BORDER = '#d6dbd3'


def gallery_frame(scene: str) -> Path | None:
    matches = sorted((GALLERY / 'frames').glob(f'*{scene}*.png'))
    return matches[0] if matches else None


def fit(image: Image.Image, width: int, height: int) -> Image.Image:
    ratio = max(width / image.width, height / image.height)
    resized = image.resize((max(1, round(image.width * ratio)), max(1, round(image.height * ratio))),
                           Image.Resampling.LANCZOS)
    left = (resized.width - width) // 2
    top = (resized.height - height) // 2
    return resized.crop((left, top, left + width, top + height))


def strip(scenes: list[str], tile: tuple[int, int], destination: Path) -> Path | None:
    tiles = []
    for scene in scenes:
        frame = gallery_frame(scene)
        if frame is not None:
            tiles.append(fit(Image.open(frame).convert('RGB'), *tile))
    if not tiles:
        return None
    gutter = 8
    sheet = Image.new('RGB', (len(tiles) * tile[0] + (len(tiles) - 1) * gutter, tile[1]), '#e4e7e0')
    for index, image in enumerate(tiles):
        sheet.paste(image, (index * (tile[0] + gutter), 0))
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination, quality=82, optimize=True)
    return destination


def grid(scenes: list[str], tile: tuple[int, int], columns: int, destination: Path) -> Path | None:
    tiles = []
    for scene in scenes:
        frame = gallery_frame(scene)
        if frame is not None:
            tiles.append(fit(Image.open(frame).convert('RGB'), *tile))
    if not tiles:
        return None
    rows = -(-len(tiles) // columns)
    gutter = 8
    sheet = Image.new('RGB', (columns * tile[0] + (columns - 1) * gutter,
                              rows * tile[1] + (rows - 1) * gutter), '#e4e7e0')
    for index, image in enumerate(tiles):
        sheet.paste(image, ((index % columns) * (tile[0] + gutter), (index // columns) * (tile[1] + gutter)))
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination, quality=82, optimize=True)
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
        parts.append(f'<text x="{x + box_w/2}" y="{y + 26}" text-anchor="middle" font-family="Inter, system-ui, sans-serif" '
                     f'font-size="15" font-weight="600" fill="{INK}">{title}</text>')
        for line_index, line in enumerate(detail.split('\n')):
            parts.append(f'<text x="{x + box_w/2}" y="{y + 48 + line_index * 16}" text-anchor="middle" '
                         f'font-family="Inter, system-ui, sans-serif" font-size="12" fill="{MUTED}">{line}</text>')
        if index < len(stages) - 1:
            ax = x + box_w + 4
            parts.append(f'<path d="M {ax} {y + box_h/2} l 12 0" stroke="{MUTED}" stroke-width="2"/>'
                         f'<path d="M {ax + 12} {y + box_h/2} l -6 -4 l 0 8 z" fill="{MUTED}"/>')
    parts.append(f'<text x="{width/2}" y="30" text-anchor="middle" font-family="Inter, system-ui, sans-serif" '
                 f'font-size="13" fill="{MUTED}">Detektion und Spur brauchen eine Kamera · Zuordnung und '
                 f'Triangulation mindestens zwei · die Anwendung nutzt drei</text>')
    parts.append(f'<rect x="{left + 4*(box_w+gap) - 6}" y="{70 + box_h + 14}" width="{box_w + 12}" height="26" '
                 f'rx="13" fill="#fdeee4"/>')
    parts.append(f'<text x="{left + 4*(box_w+gap) + box_w/2}" y="{70 + box_h + 32}" text-anchor="middle" '
                 f'font-family="Inter, system-ui, sans-serif" font-size="12" fill="{ACCENT}">'
                 f'hier entscheidet sich alles</text>')
    parts.append('</svg>')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text('\n'.join(parts), encoding='utf-8')
    return destination


def envelope_svg(destination: Path) -> Path | None:
    points = []
    for score in sorted((SCORES / 'envelope-c1').glob('*/score.json')):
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
             f'<line x1="{pad}" y1="{height-pad}" x2="{width-pad}" y2="{height-pad}" stroke="{BORDER}" stroke-width="1"/>',
             f'<line x1="{pad}" y1="{pad}" x2="{pad}" y2="{height-pad}" stroke="{BORDER}" stroke-width="1"/>']
    for fraction in (0, 0.25, 0.5):
        y = height - pad - fraction * (height - 2 * pad)
        parts.append(f'<line x1="{pad}" y1="{y:.1f}" x2="{width-pad}" y2="{y:.1f}" stroke="{BORDER}" stroke-dasharray="2 4"/>')
        parts.append(f'<text x="{pad-8}" y="{y+4:.1f}" text-anchor="end" font-family="Inter, sans-serif" font-size="11" '
                     f'fill="{MUTED}">{int(fraction*100)} %</text>')
    parts.append('<polyline points="' + ' '.join(f'{x:.1f},{y:.1f}' for x, y in xy) + f'" fill="none" stroke="{ACCENT}" stroke-width="2"/>')
    for (roi, _), (x, y) in zip(points, xy):
        parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{ACCENT}"/>')
        parts.append(f'<text x="{x:.1f}" y="{height-pad+18}" text-anchor="middle" font-family="Inter, sans-serif" '
                     f'font-size="11" fill="{MUTED}">{roi:.1f} m</text>')
    parts.append(f'<text x="{width/2}" y="{height-8}" text-anchor="middle" font-family="Inter, sans-serif" font-size="12" '
                 f'fill="{MUTED}">ROI-Größe — die sichtbare Silhouette bleibt bei 8 px, der Recall fällt nicht, er steht still</text>')
    parts.append('</svg>')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text('\n'.join(parts), encoding='utf-8')
    return destination


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    print(strip(['flat-calm-solo', 'mixed-high-res', 'three-close', 'calm-pair-wide'], (300, 210), OUT / 'hero.jpg'))
    print(grid(['treading-calm', 'close-pair-mixed', 'three-close', 'irregular-motion'], (330, 240), 2,
               OUT / 'detections.jpg'))
    print(pipeline_svg(OUT / 'pipeline.svg'))
    print(envelope_svg(OUT / 'envelope.svg'))


if __name__ == '__main__':
    main()
