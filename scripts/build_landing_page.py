"""Startseite unter docs/index.html — die Seite, die GitHub Pages ohne Pfad ausliefert.

Wird beim Bauen aus denselben Zahlen erzeugt wie die Review-Galerie: die Kennzahlen
kommen aus den gespeicherten `score.json`-Dateien, die Schaubilder aus `docs/img/`.
"""

from __future__ import annotations

import html
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / 'docs'
GITHUB = 'https://github.com/liamlangedev/ocean-drowning-sim-clean'


def tiles(totals: dict) -> str:
    entries = (
        (totals['scenes'], 'Szenen gerendert und ausgewertet'),
        (totals['triangulated'], f'Weltpositionen aus 2+ Kameras, von {totals["positions"]}'),
        (f'{totals["median_recall"] * 100:.0f} %', 'Median-Recall über beide Review-Serien'),
        ('8 px', 'Kopfhöhe eines Kraulschwimmers im Bild'),
    )
    return ('<dl class="kpis">' + ''.join(
        f'<div class="kpi"><dd class="kpi__value">{html.escape(str(value))}</dd>'
        f'<dt class="kpi__label">{html.escape(label)}</dt></div>'
        for value, label in entries) + '</dl>')


def build(totals: dict, destination: Path = DOCS / 'index.html') -> Path:
    page = f"""<!doctype html>
<html lang="de">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="Seewacht: synthetische Strandszenen, Mehrkamera-Detektion und Triangulation mit gemessenen Zahlen und dokumentierten Grenzen. Forschungsdemo, kein Rettungssystem.">
<title>Seewacht — Badeaufsicht aus mehreren Kameras</title>
<link rel="stylesheet" href="ui/tokens.css">
<link rel="stylesheet" href="ui/base.css">
<link rel="stylesheet" href="ui/home.css">
</head>
<body>
<header class="app-header"><div class="app-header__inner">
<a class="brand" href="#top"><span class="brand__mark" aria-hidden="true">≈</span>Seewacht<span class="brand__sub">Forschungsdemo</span></a>
<nav class="nav" aria-label="Seitennavigation">
<a class="nav__link" href="pipeline.html">Pipeline</a>
<a class="nav__link" href="review-gallery/">Auswertung</a>
<a class="nav__link" href="{GITHUB}">Quelltext</a>
</nav>
</div></header>
<main id="top" class="container">
<section class="lead-block">
<p class="eyebrow">Synthetische Strandszenen · Mehrkamera</p>
<h1>Eine Person im Wasser finden, ausrechnen, wo sie ist — und ehrlich sagen, wo das aufhört.</h1>
<p class="lead">Drei kalibrierte Kameras, ein gepinnter Open-Source-Detektor, Triangulation bis zur Position.
Alles synthetisch gerendert: keine echten Strände, keine Rettungsentscheidung. Jede Zahl hier stammt aus
einem gespeicherten Lauf, den man nachrechnen kann.</p>
{tiles(totals)}
</section>

<figure class="figure">
<img src="img/hero.jpg" alt="Dieselbe Szene aus drei Kameras, die Person im gelben Ring markiert">
<figcaption>Eine Szene, ein Zeitpunkt, drei Kameras. Die Person ist 17 px hoch im 1280-px-Bild — das ist das eigentliche Problem.</figcaption>
</figure>

<section>
<h2>Die Kette</h2>
<img class="wide" src="img/pipeline.svg" alt="Verarbeitungskette: Szenen, Detektion, Spur, Zuordnung, Position, Zustand, Hinweis">
<p class="lead">Jede Stufe schreibt ein Artefakt, das die nächste liest. Detektion und Spur brauchen eine Kamera,
Zuordnung und Triangulation mindestens zwei, die Anwendung nutzt drei. <a href="pipeline.html">Stufe für Stufe erklärt</a>.</p>
</section>

<section>
<h2>Was die Szenen zeigen</h2>
<img class="wide" src="img/scenes.jpg" alt="Sechs Szenen von ruhiger See bis Gegenlicht mit Recall je Szene">
<p class="lead">Wasser, Licht, Wellenhöhe und Figurenzahl variieren. Der Recall fällt dort, wo die Silhouette
verschwindet: 100 % bei einer Figur im flachen Wasser, 0 % bei einem Kraulschwimmer. <a href="review-gallery/">Alle {totals['scenes']} Szenen</a>.</p>
</section>

<section>
<h2>Position im Wasser</h2>
<img class="wide" src="img/triangulation.svg" alt="Draufsicht: berechnete Positionen gegen die Referenz des Simulators">
<p class="lead">Orange: aus den Kamerabildern berechnet. Grün: Referenz des Simulators. Ein Median von
Zentimetern auf einer {totals['triangulated']}-Punkt-Messung — <a href="review-gallery/">die Fehlerverteilung je Szene steht in der Auswertung</a>.</p>
</section>

<section>
<h2>Wo es aufhört</h2>
<img class="wide" src="img/envelope.svg" alt="Recall über ROI-Größe: keine Verbesserung beim Näherrendern">
<p class="lead">Näher rendern hilft nicht, steiler stellen auch nicht. Ein auf dieser Domäne trainierter Detektor
wäre die nächste Stufe — das ist eine Entscheidung, kein Bugfix. <a href="{GITHUB}/blob/main/docs/abschluss-zwischenstand.md">Abschlussstand</a>.</p>
</section>
</main>
<footer class="page-footer"><div class="page-footer__inner">
<p>Forschungsdemo, nicht kommerziell. Keine Aussage über reale Strände oder Menschen.</p>
<p><a href="{GITHUB}">Quelltext</a> · <a href="pipeline.html">Pipeline</a> · <a href="review-gallery/">Auswertung</a></p>
</div></footer>
</body>
</html>
"""
    destination.write_text(page, encoding='utf-8')
    return destination
