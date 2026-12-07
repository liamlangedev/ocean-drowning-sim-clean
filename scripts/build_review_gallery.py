"""Statische Review-Galerie: alle ausgewerteten Szenen mit Zahlen und markierten Frames.

Liest ausschließlich gespeicherte Läufe (`score.json` neben `tile-*.json`), zeichnet pro Szene
einen repräsentativen Frame mit Referenzboxen und Detektionen und schreibt eine eigenständige
`index.html` plus Bilddateien. Kein Modell, kein Blender, kein Netzwerk.
"""

from __future__ import annotations

import argparse
import html
import json
import shutil
import statistics as st
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw

REFERENCE_COLOUR = (14, 90, 84)     # --c-brand
DETECTION_COLOUR = (194, 65, 12)    # --c-accent
MAX_CARDS = 40

SERIES = (
    ('review-inference-v2', 'Review-Set v1 — sieben Szenen, drei Kameras',
     'Unabhängige Szenen aus dem ersten Durchgang. Alle Werte bei 256-px-Ausschnitten, Inferenz ohne Referenzen.'),
    ('review-v2-inference', 'Review-Set v2 — Nähe, Licht und Verhalten',
     'Zweite Serie: kleineres ROI, Gegenlicht, Seitenlicht, mehr Personen. Gleiche Schwellen wie oben.'),
    ('envelope-c1', 'Messreihe — ein Schwimmer, eine Kamera, ROI 1,5 bis 6,0 m',
     'Nur das ROI verändert. Die sichtbare Höhe bleibt bei etwa 8 px; Nähe allein löst die Erkennung nicht.'),
    ('steep-c1', 'Messreihe — steilere Kamera, ein Schwimmer',
     'Kamerahöhe 3,2 m gegen 8,0 m. Die Silhouette wird doppelt so hoch (8 auf 19 px), die Erkennung '
     'aber schlechter: von oben durch die Wasseroberfläche sieht ein Schwimmer für ein COCO-Modell weniger '
     'nach Mensch, nicht mehr.'),
)


@dataclass
class Card:
    series: str
    scene: str
    episode: Path
    result: Path
    report: dict


def classify(path: Path) -> str | None:
    for key, _, _ in SERIES:
        if key in path.parts:
            return key
    return None


def collect(root: Path) -> list[Card]:
    cards = []
    for score in sorted(root.rglob('score.json')):
        series = classify(score)
        if series is None:
            continue
        data = json.loads(score.read_text(encoding='utf-8'))
        for report in data.get('reports', []):
            episode = Path(report.get('episode') or '')
            if not episode.is_dir():
                continue
            cards.append(Card(series, report['scene'], episode, Path(report['result']), report))
    return cards


def pick_frame(card: Card) -> tuple[int, str] | None:
    """Frame mit triangulierter Position bevorzugt, sonst der mit den meisten Detektionen."""
    frames = json.loads(card.result.read_text(encoding='utf-8'))['frames']
    best = None
    for frame in frames:
        triangulated = sum(1 for entry in frame['world'] if len(entry['position'].get('views', [])) >= 2)
        detections = sum(len(boxes) for boxes in frame['detections'].values())
        score = (triangulated, detections)
        if best is None or score > best[0]:
            best = (score, frame['index'])
    if best is None or best[0] == (0, 0):
        return None
    index = best[1]
    frame = frames[index]
    camera = max(frame['detections'], key=lambda name: len(frame['detections'][name]))
    return index, camera


def crop_window(image: Image.Image, boxes: list[list[float]]) -> tuple[int, int, int, int]:
    """Ausschnitt um alle Boxen, damit ein 8-px-Kopf im Demo überhaupt sichtbar ist."""
    if not boxes:
        return 0, 0, image.width, image.height
    left = min(box[0] for box in boxes)
    top = min(box[1] for box in boxes)
    right = max(box[2] for box in boxes)
    bottom = max(box[3] for box in boxes)
    pad = max(24, int(0.6 * max(right - left, bottom - top)))
    return (max(0, int(left - pad)), max(0, int(top - pad)),
            min(image.width, int(right + pad)), min(image.height, int(bottom + pad)))


def annotate(card: Card, index: int, camera: str, destination: Path, width: int = 760) -> Path | None:
    source = card.episode / 'frames' / camera / f'{index:06d}.png'
    if not source.is_file():
        return None
    labels = [json.loads(line) for line in (card.episode / 'labels.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()]
    frame = json.loads(card.result.read_text(encoding='utf-8'))['frames'][index]
    reference = []
    for actor in labels[index]['actors']:
        view = actor['views'].get(camera, {})
        if view.get('visible') and view.get('bbox_xyxy_px'):
            reference.append(view['bbox_xyxy_px'])
    detections = frame['detections'][camera]
    image = Image.open(source).convert('RGB')
    # Ausschnitt um die Referenz; sonst um die beste Detektion. Verstreute Fehltreffer sollen das Bild nicht verkleinern.
    anchor = reference or ([max(detections, key=lambda box: box[4])[:4]] if detections else [])
    left, top, right, bottom = crop_window(image, anchor)
    image = image.crop((left, top, right, bottom))
    scale = max(2, min(8, round(width / max(1, image.width))))
    image = image.resize((image.width * scale, image.height * scale), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(image)
    for box in reference:
        draw.rectangle([(box[0] - left) * scale, (box[1] - top) * scale,
                        (box[2] - left) * scale, (box[3] - top) * scale], outline=REFERENCE_COLOUR, width=2)
    for x1, y1, x2, y2, confidence in detections:
        if x2 < left or x1 > right or y2 < top or y1 > bottom:
            continue  # Detektionen außerhalb des Ausschnitts bleiben in den Zahlen, nicht im Bild
        draw.rectangle([(x1 - left) * scale, (y1 - top) * scale,
                        (x2 - left) * scale, (y2 - top) * scale], outline=DETECTION_COLOUR, width=2)
        draw.text((max(0, (x1 - left) * scale + 3), max(0, (y1 - top) * scale - 11)),
                  f'{confidence:.2f}', fill=DETECTION_COLOUR)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.suffix == '.jpg':
        image.save(destination, quality=72, optimize=True)
    else:
        image.save(destination, optimize=True)
    return destination


def percent(value) -> str:
    return '—' if value is None else f'{value * 100:.0f} %'


def metres(value) -> str:
    return '—' if value is None else f'{value:.3f} m'.replace('.', ',')


PRIMARY_TILE = 256


def primary(cards: list[Card]) -> list[Card]:
    """Eine Zeile je Szene: der gewählte 256-px-Ausschnitt, sonst der einzige Lauf."""
    grouped: dict[tuple[str, str], list[Card]] = {}
    for card in cards:
        grouped.setdefault((card.series, card.scene), []).append(card)
    chosen = []
    for group in grouped.values():
        preferred = [c for c in group if c.report.get('tile_size') in (None, PRIMARY_TILE)]
        chosen.append((preferred or group)[0])
    return chosen


def series_table(cards: list[Card]) -> str:
    rows = []
    for card in sorted(primary(cards), key=lambda c: -c.report['detection']['0.3']['at_010']['recall']):
        report = card.report
        world = report['world']
        rows.append(
            '<tr>'
            f'<td class="scene">{html.escape(card.scene)}</td>'
            f'<td class="number">{percent(report["detection"]["0.3"]["at_010"]["recall"])}</td>'
            f'<td class="number">{percent(report["detection"]["0.3"]["at_050"]["recall"])}</td>'
            f'<td class="number">{world["positions"]}</td>'
            f'<td class="number">{world["triangulated"]}</td>'
            f'<td class="number">{metres(world["median_error_m"])}</td>'
            f'<td class="number">{metres(world["triangulated_median_error_m"])}</td>'
            '</tr>')
    return (
        '<table class="data">'
        '<thead><tr><th scope="col">Szene</th>'
        '<th scope="col" class="number">Recall<br><span class="unit">IoU 0,3</span></th>'
        '<th scope="col" class="number">Recall<br><span class="unit">IoU 0,3 &amp; Score 0,5</span></th>'
        '<th scope="col" class="number">Welt-<br>positionen</th>'
        '<th scope="col" class="number">davon<br>trianguliert</th>'
        '<th scope="col" class="number">Median-<br>fehler</th>'
        '<th scope="col" class="number">Median-Fehler<br><span class="unit">trianguliert</span></th></tr></thead>'
        '<tbody>' + ''.join(rows) + '</tbody></table>')


def cards_html(cards: list[Card], output: Path, width: int = 760, suffix: str = '.png', limit: int = MAX_CARDS) -> str:
    blocks = []
    for card in sorted(primary(cards), key=lambda c: -c.report['detection']['0.3']['at_010']['recall'])[:limit]:
        chosen = pick_frame(card)
        picture = ''
        if chosen is not None:
            index, camera = chosen
            name = f'frames/{card.series}-{card.scene}-{camera}-{index:06d}{suffix}'
            if annotate(card, index, camera, output / name, width):
                picture = (f'<figure><img src="{name}" alt="Frame {index} aus {html.escape(card.scene)}, '
                           f'Kamera {camera}, Referenzboxen grün, Detektionen orange">'
                           f'<figcaption>Kamera {camera}, Frame {index} · grün = Referenz, orange = Detektion mit Score'
                           f'</figcaption></figure>')
        if not picture:
            picture = ('<p class="empty">Keine Detektion in 16 Zeitpunkten — deshalb kein Bild. '
                       'Genau dieser Ausfall ist der Befund.</p>')
        world = card.report['world']
        blocks.append(
            f'<article class="card">'
            f'<div class="card__head"><h3>{html.escape(card.scene)}</h3>'
            f'<span class="badge badge--{"ok" if world["triangulated"] else ("warn" if world["positions"] else "danger")}">'
            f'{world["triangulated"]} trianguliert</span></div>'
            f'{picture}'
            f'<dl class="facts">'
            f'<div><dt>Detektionen</dt><dd>{card.report["detection"]["0.3"]["detections"]}</dd></div>'
            f'<div><dt>Referenzen</dt><dd>{card.report["detection"]["0.3"]["truths"]}</dd></div>'
            f'<div><dt>Weltpositionen</dt><dd>{world["positions"]}</dd></div>'
            f'<div><dt>Median-Fehler</dt><dd>{metres(world["median_error_m"])}</dd></div>'
            f'</dl></article>')
    return '<div class="grid">' + ''.join(blocks) + '</div>'


def envelope_chart(cards: list[Card]) -> str:
    points = []
    for card in primary(cards):
        try:
            roi = float(card.scene.split('-')[1].replace('p', '.'))
        except (IndexError, ValueError):
            continue
        points.append((roi, card.report['detection']['0.3']['at_010']['recall']))
    if not points:
        return ''
    points.sort()
    width, height, pad = 640, 220, 36
    step = (width - 2 * pad) / max(1, len(points) - 1)
    coordinates = [(pad + index * step, height - pad - recall * (height - 2 * pad))
                   for index, (_, recall) in enumerate(points)]
    line = ' '.join(f'{x:.1f},{y:.1f}' for x, y in coordinates)
    dots = ''.join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4"></circle>' for x, y in coordinates)
    ticks = ''.join(f'<text x="{x:.1f}" y="{height - pad + 16}" text-anchor="middle">{roi:.1f} m</text>'
                    for (roi, _), (x, _) in zip(points, coordinates))
    return (f'<figure class="chart"><svg viewBox="0 0 {width} {height}" role="img" '
            f'aria-label="Recall über ROI-Größe">'
            f'<line x1="{pad}" y1="{height - pad}" x2="{width - pad}" y2="{height - pad}" class="axis"></line>'
            f'<polyline points="{line}" class="series"></polyline>{dots}{ticks}'
            f'</svg><figcaption>Recall (IoU 0,3) über der ROI-Größe — kein Trend, weil die sichtbare Höhe konstant bleibt.'
            f'</figcaption></figure>')


def summary(cards: list[Card]) -> dict:
    cards = primary(cards)
    recalls = [c.report['detection']['0.3']['at_010']['recall'] for c in cards]
    reviews = [c for c in cards if c.series in ('review-inference-v2', 'review-v2-inference')]
    scored = [c.report['detection']['0.3']['at_010']['recall'] for c in reviews
              if c.report['detection']['0.3']['truths'] >= 20]
    return {'scenes': len(cards),
            'detections': sum(c.report['detection']['0.3']['detections'] for c in cards),
            'references': sum(c.report['detection']['0.3']['truths'] for c in cards),
            'positions': sum(c.report['world']['positions'] for c in cards),
            'triangulated': sum(c.report['world']['triangulated'] for c in cards),
            'median_recall': round(st.median(scored), 3) if scored else None,
            'with_signal': sum(1 for c in cards if c.report['detection']['0.3']['at_010']['recall'] >= 0.3)}


def build(root: Path, output: Path, compact: bool = False) -> Path:
    width, suffix, limit = (460, '.jpg', 10) if compact else (760, '.png', MAX_CARDS)
    cards = collect(root)
    if not cards:
        raise ValueError(f'keine score.json unter {root}')
    output.mkdir(parents=True, exist_ok=True)
    ui = Path(__file__).resolve().parent.parent / 'src' / 'ocean_sim' / 'ui'
    for name in ('tokens.css', 'base.css'):
        shutil.copyfile(ui / name, output / name)
    if (ui / 'fonts').is_dir():
        shutil.copytree(ui / 'fonts', output / 'fonts', dirs_exist_ok=True)
    shutil.copyfile(ui / 'gallery.css', output / 'gallery.css')
    totals = summary(cards)
    sections = []
    for key, title, lead in SERIES:
        group = [c for c in cards if c.series == key]
        if not group:
            continue
        chart = envelope_chart(group) if key == 'envelope-c1' else ''
        sections.append(f'<section><h2>{html.escape(title)}</h2><p class="lead">{html.escape(lead)}</p>'
                        f'{chart}{series_table(group)}{cards_html(group, output, width, suffix, limit)}</section>')
    page = f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Seewacht — Review-Auswertung</title>
<link rel="stylesheet" href="tokens.css">
<link rel="stylesheet" href="base.css">
<link rel="stylesheet" href="gallery.css">
</head>
<body>
<header class="app-header"><div class="app-header__inner">
<a class="brand" href="#"><span class="brand__mark" aria-hidden="true">S</span>Seewacht<span class="brand__sub">Review-Auswertung</span></a>
<p class="note">Alle Zahlen stammen aus gespeicherten Läufen auf synthetischen Szenen. Keine realen Strände, keine Notfalldiagnose.</p>
</div></header>
<main>
<section class="intro">
<h1>Was gemessen wurde</h1>
<p class="lead">{totals['scenes']} ausgewertete Szenen, {totals['references']} Referenzbeobachtungen,
{totals['detections']} Detektionen, {totals['positions']} Weltpositionen, davon {totals['triangulated']} aus
mindestens zwei Kameras. Median-Recall {percent(totals['median_recall'])} über die 23 Szenen der beiden
Review-Serien; {totals['with_signal']} Szenen erreichen 30 % oder mehr. Inferenz lief ohne Referenzen,
die Auswertung liest sie erst danach. Die beiden unteren Messreihen wechseln bewusst nur eine Größe.</p>
<div class="alert alert--info"><p><strong>Grenze, die offen bleibt.</strong> Ein kraulender Schwimmer zeigt im Bild nur einen etwa 8 px hohen Kopfstreifen. Bei ROI 1,5 bis 6,0 m bleibt
diese Höhe gleich; der beste Score liegt bei 0,39 und damit unter der Spurstartschwelle. Näher rendern hilft nicht.
Sichtbare Zustände — tretend, aktiv, passiv — werden dagegen gefunden und trianguliert.</p></div>
</section>
{''.join(sections)}
<section><h2>Was diese Zahlen nicht sagen</h2><ul class="limits">
<li>Keine Aussage über reale Strände, echte Menschen oder Rettungssituationen.</li>
<li>Referenzen sind Oberflächenstichproben, keine Pixelmasken; deshalb ist Recall bei IoU 0,3 das Hauptmaß.</li>
<li>Beobachtungen über die Zeit, nicht verschiedene Personen.</li>
<li>Spurstartschwelle und Klassifikator sind unkalibriert.</li>
</ul></section>
</main>
<footer class="app-footer"><div class="app-footer__inner"><p class="app-footer__note">
Erzeugt mit <code>scripts/build_review_gallery.py</code> aus <code>score.json</code>-Dateien.
</p></div></footer>
</body>
</html>
"""
    index = output / 'index.html'
    index.write_text(page, encoding='utf-8')
    return index


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('outputs/quality-v4/m2-autonomous'))
    parser.add_argument('--output', type=Path, default=Path('outputs/quality-v4/m2-autonomous/review-gallery'))
    parser.add_argument('--compact', action='store_true',
                        help='kleine JPEGs und weniger Karten, für einen versionierten Mitschnitt')
    args = parser.parse_args()
    index = build(args.root, args.output, args.compact)
    print(index)


if __name__ == '__main__':
    main()
