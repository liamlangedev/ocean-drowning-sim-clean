# Seewacht — Badeaufsicht aus mehreren Kameras

Synthetische Strandszenen, Personendetektion, kamerübergreifende Zuordnung und Triangulation bis zur Position im Wasser — mit ehrlichen Zahlen und gemessenen Grenzen.

<img alt="Drei Kameras derselben Szene, je mit Referenz- und Detektionsbox" src="https://raw.githubusercontent.com/liamlangedev/ocean-drowning-sim-clean/main/docs/img/hero.jpg" width="900">

<sub>Eine Szene, ein Zeitpunkt, drei kalibrierte Kameras — links und rechts schräg, in der Mitte frontal. Der gelbe Ring markiert dieselbe Person: 17 px hoch im 1280-px-Bild. Genau darum geht es hier.</sub>

<p>
<a href="https://github.com/liamlangedev/ocean-drowning-sim-clean/actions/workflows/pipeline.yml"><img alt="CI" src="https://github.com/liamlangedev/ocean-drowning-sim-clean/actions/workflows/pipeline.yml/badge.svg"></a>
<img alt="180 Tests bestanden" src="https://img.shields.io/badge/tests-180-0e5a54">
<img alt="Python 3.12" src="https://img.shields.io/badge/python-3.12-0e5a54">
<img alt="Status: Forschungsdemo" src="https://img.shields.io/badge/status-Forschungsdemo-c2410c">
<img alt="Nutzung: nicht kommerziell" src="https://img.shields.io/badge/nutzung-nicht%20kommerziell-5d6d66">
</p>

**Direkt ansehen:** [Review-Galerie mit allen 31 Szenen](https://liamlangedev.github.io/ocean-drowning-sim-clean/review-gallery/) · [Pipeline erklärt](https://liamlangedev.github.io/ocean-drowning-sim-clean/pipeline.html)

> **Kein Rettungs- oder Alarmsystem.** Alles hier ist synthetisch: gerenderte Szenen, ein gepinnter Open-Source-Detektor, gemessene Fehler. Es gibt keine Aussage über reale Strände.

**Inhalt:** [Was es macht](#was-es-macht) · [Ergebnisse](#was-gemessen-ist) · [Grenzen](#der-befund-der-bleibt) · [Schnellstart](#schnellstart) · [Aufbau](#aufbau) · [Dokumentation](#dokumentation) · [Was fehlt](#was-fehlt)

## Was es macht

<img alt="Verarbeitungskette" src="https://raw.githubusercontent.com/liamlangedev/ocean-drowning-sim-clean/main/docs/img/pipeline.svg" width="900">

Szenen erzeugen → detektieren → pro Kamera verfolgen → dieselbe Person über Kameras zuordnen → Position im Wasser berechnen → Zustand bewerten → Hinweis mit Bildbeleg für den Menschen.

Jede Stufe hat einen eigenen Fehlermodus und wird einzeln gegen Simulatorreferenzen geprüft, statt „läuft doch" zu behaupten. Die Inferenz läuft auf exportierten Runtime-Paketen **ohne Ground Truth**; Referenzen werden erst bei der Auswertung gelesen.

**Kameras: so wenige wie möglich, so viele wie nötig.** Detektion und Spur brauchen eine Kamera. Zuordnung und Triangulation brauchen mindestens zwei, die Anwendung nutzt drei. Eine Szene deklariert ihre Kameras über `camera.names`; Erkennungsserien mit einer Kamera kosten ein Drittel der Renderzeit (36–80 s statt 110–325 s je Szene).

### Was die Szenen zeigen

<img alt="Sechs Szenen: ruhige See, Gegenlicht, raues Wasser, mehrere Figuren" src="https://raw.githubusercontent.com/liamlangedev/ocean-drowning-sim-clean/main/docs/img/scenes.jpg" width="900">

Sechs von 31 Szenen mit demselben Detektor. Wasser, Licht, Wellenhöhe, Figurenzahl und Abstand zur Kamera werden variiert — und der Recall fällt dort, wo die Silhouette verschwindet: 100 % bei einer Figur im flachen Wasser, 0 % bei einem Kraulschwimmer, von dem nur die Kopfoberseite zu sehen ist. Alle 31 Szenen stehen in der [Review-Galerie](https://liamlangedev.github.io/ocean-drowning-sim-clean/review-gallery/).

## Was gemessen ist

31 Szenen, 1.968 Referenzbeobachtungen, 6.396 Detektionen, 137 Weltpositionen — davon 59 aus mindestens zwei Kameras. Alle Werte bei 256-px-Ausschnitten, Schwelle 0,10, Zuordnung bei IoU 0,3.

| Szene | Recall | Weltpositionen | davon trianguliert | Fehler trianguliert |
|---|---:|---:|---:|---:|
| `flat-calm-solo` — eine Figur, ruhiges Wasser | 100 % | 34 | 13 | 0,111 m |
| `treading-calm` — eine tretende Figur | 81 % | 5 | 0 | 0,268 m |
| `mixed-high-res` — drei Figuren, 1280 px | 75 % | 21 | 16 | 0,169 m |
| `irregular-motion` — zwei Figuren, unregelmäßig | 60 % | 18 | 8 | 0,056 m |
| `three-close` — drei Figuren dicht beieinander | 60 % | 22 | 1 | 0,754 m |
| `calm-pair-wide` — Paar, ruhige See | 49 % | 13 | 9 | 0,028 m |
| `mixed-rough-water` — vier Figuren, Welle 0,35 | 29 % | 6 | 2 | 0,395 m |
| `swimming-varied` — ein Kraulschwimmer | **0 %** | 0 | 0 | – |

Median-Recall über die 23 Szenen der beiden Review-Serien: **40 %**; 15 Szenen erreichen 30 % oder mehr. 256-px-Ausschnitte sind durchgängig die beste Wahl — 384 px wurde in sechs Szenen gegengeprüft und war nie besser.

<img alt="Übersicht und Ausschnitt derselben Figur: grün Referenz, orange Detektion" src="https://raw.githubusercontent.com/liamlangedev/ocean-drowning-sim-clean/main/docs/img/zoom.jpg" width="900">

Dieselbe Figur, einmal im ganzen Wasserband und einmal vierfach vergrößert. Grün = Referenz des Simulators, orange = Detektion. Die Referenz umfasst nur den sichtbaren Teil der Person — deshalb ist IoU 0,3 das Hauptmaß und nicht 0,5: ein korrekter Treffer erreicht oft nur 0,3 bis 0,5, weil die Boxen unterschiedlich groß sind, nicht weil die Person verfehlt wurde.

### Position im Wasser

<img alt="Draufsicht: berechnete Positionen gegen Referenz, elf Triangulationen einer Figur" src="https://raw.githubusercontent.com/liamlangedev/ocean-drowning-sim-clean/main/docs/img/triangulation.svg" width="900">

Elf Triangulationen einer Figur aus `mixed-high-res`, Draufsicht. Orange: aus den Kamerabildern berechnet, grün: Referenz des Simulators. Median 0,04 m Abweichung, 90 % unter 0,27 m. Über alle drei Figuren der Szene liegt der Median bei 0,17 m (Tabelle oben) — die Ausreißer sind Figuren am Bildrand mit nur zwei Ansichten.

<img alt="Detektionen, bestätigte Spuren und Triangulation je Zeitpunkt" src="https://raw.githubusercontent.com/liamlangedev/ocean-drowning-sim-clean/main/docs/img/timeline.svg" width="900">

Derselbe Lauf über 16 Zeitpunkte: Detektionen und bestätigte Spuren je Zeitpunkt, darunter die Zeitpunkte mit gültiger Position. Die Lücken sind der eigentliche Befund — eine Spur existiert nur, wenn genug Treffer zusammenkommen.

### Der Befund, der bleibt

<img alt="Recall über ROI-Größe" src="https://raw.githubusercontent.com/liamlangedev/ocean-drowning-sim-clean/main/docs/img/envelope.svg" width="900">

Ein kraulender Schwimmer zeigt im Bild nur einen etwa **8 px hohen Kopfstreifen**. Zwei Messreihen schließen die naheliegenden Auswege aus:

- **Näher rendern hilft nicht.** ROI 1,5 bis 6,0 m: die sichtbare Höhe bleibt 8 px, bester Score 0,39, keine bestätigte Spur.
- **Steiler stellen hilft nicht.** Kamerahöhe 3,2 → 8,0 m verdoppelt die Silhouette auf 19 px — die Erkennung wird schlechter (0,18 → 0,11), weil ein Schwimmer von oben durch die Wasseroberfläche für ein COCO-Modell weniger nach Mensch aussieht.

Damit bleibt ein auf dieser Domäne trainierter Detektor — oder die dokumentierte Grenze. Beides ist eine Entscheidung, kein Bugfix.

### Weitere gemessene Grenzen

- **Detektion ohne Spurstart:** 8–9 Treffer über Score 0,50 auf 48 Kameraframes reichen für keine bestätigte Spur. Ab etwa 25–35 Treffern entstehen Spuren.
- **Gegenlicht** kostet fast alles (Recall 0,06), **raues Wasser** ebenfalls (0,29 bei vier Figuren).
- **Referenzen sind Oberflächenstichproben**, keine Pixelmasken. Ein korrekter Treffer erreicht deshalb oft nur IoU 0,3–0,5; darum ist IoU 0,3 das Hauptmaß.

## Schnellstart

```bash
uv sync --locked
uv pip install --python .venv/bin/python opencv-python-headless==4.12.0.88
# YOLOX-S-Gewichte als outputs/models/yolox.onnx ablegen (Link unten) oder --weights übergeben

# Tests (ohne GPU, ohne Netzwerk)
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p 'test_*.py'

# Eine Szene bewerten: Inferenz ohne Referenzen, Auswertung danach
PYTHONPATH=src python scripts/export_runtime.py "$EPISODE" --output "$RUNTIME"
PYTHONPATH=src python scripts/assist_run.py "$RUNTIME" \
  --weights outputs/models/yolox.onnx --output "$RESULT" --tile-size 256
PYTHONPATH=src python scripts/review_score.py "$EPISODE" "$RESULT" --output "$SCORE"

# Review-Galerie aus allen gespeicherten Läufen bauen (statisch, ohne Server)
PYTHONPATH=src python scripts/build_review_gallery.py
```

Die Galerie liegt danach unter `outputs/quality-v4/m2-autonomous/review-gallery/index.html`: jede Szene mit Kennzahlen und markiertem Ausschnitt, dazu die beiden Messreihen. Ein kompakter Mitschnitt liegt im Repository unter [docs/review-gallery/](docs/review-gallery/index.html) und ist als [GitHub-Page](https://liamlangedev.github.io/ocean-drowning-sim-clean/review-gallery/) veröffentlicht.

YOLOX-S-Gewichte: [opencv/object_detection_yolox](https://huggingface.co/opencv/object_detection_yolox/blob/78c368f74ce73ee28fc7a1be418a598c71b58b52/object_detection_yolox_2022nov.onnx) (Apache-2.0), SHA-256 `c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063`. Der Adapter prüft den Hash.

## Demo

[Vorführpaket mit 17 Simulationen und YOLOX](https://github.com/liamlangedev/ocean-drowning-sim-clean/releases/tag/strand-demo-v2): ZIP entpacken, `python3 -m http.server 8091 --bind 127.0.0.1`, dann <http://127.0.0.1:8091>. Zeigt alle Szenen in drei synchronen Kameraperspektiven; unter **Teachable Machine** liegen vier Beispielklassen und 96 Trainingsbilder zum Download.

Lokal bauen: `python3 scripts/build_station.py --output outputs/strand-demo`. Die [Pipeline-Seite](docs/pipeline.html) erklärt die Kette Stufe für Stufe und ist auch in der Stranddemo verlinkt. Alle Oberflächen teilen das Designsystem unter `src/ocean_sim/ui` (`tokens.css`, `base.css`, Inter Variable unter SIL OFL 1.1).

## Aufbau

```
src/ocean_sim/          Simulation: Physik, Wellen, Projektion, Blender-Episode
  runtime/              Vertrag, Export ohne Ground Truth, Engine, Tracking, Events
  rendering/            Rezept, Budgets, Wasser, Figuren
  ui/                   Designsystem (tokens.css, base.css) für alle Oberflächen
scripts/                CLI: rendern, exportieren, auswerten, Galerie, Demo bauen
tests/                  180 Unittests, keine GPU nötig
docs/                   Schemata, Entscheidungen, Messreihen, Abschlussstand
configs/                Szenen- und Renderrezepte
```

## Dokumentation

| Dokument | Inhalt |
|---|---|
| [Abschluss-Zwischenstand](docs/abschluss-zwischenstand.md) | Was geprüft ist, welche Grenzen gemessen sind, was blockiert bleibt |
| [Review-Szenen](docs/m2-review-scenes.md) | Alle Tabellen, Messreihen und die Detektionsgrenze |
| [Runtime-Schema](docs/runtime-schema.md) | Manifest, Kamera-Teilmengen, Ausschnittmodus, Fehlerverhalten |
| [Detektorprobe](docs/m2-detector-probe.md) | Erste echte Detektor-Triangulation, Auflösungs- und Ausschnittvergleich |
| [Renderqualität V4](docs/render-quality-v4.md) | Figuren, Materialien, Wasser, Abnahmebogen |
| [Kamera und Triangulation](docs/camera-triangulation.md) | Kalibrierbares Mehrkamera-Layout und seine Grenzen |
| [Entscheidungen](docs/decisions.md) | Warum welche Modelle, Lizenzen und Grenzen |
| [Setup und Training](docs/setup-und-training.md) | Demo, Pilot, Colab, Video-Training, echte Daten |
| [Pipeline erklärt](docs/pipeline.html) | Die Kette als Seite, Stufe für Stufe |
| [Roadmap](ROADMAP.md) · [Plan](PLAN.md) | Aufgaben mit Status und Nachweisen · technischer Masterplan |

## Was fehlt

- **Klassifikator-Vergleich A/B:** kein Teachable-Machine-Export und kein ladbarer ViViT-Checkpoint im Bestand. Ohne diese Dateien nicht bewertbar.
- **Privates Dataset:** Privatsphäre nicht belegt, deshalb kein Training und keine Submission.
- **Bedienabnahme:** Orchestrator, TM-Brücke und Oberfläche sind per HTTP getestet; ein echter Browser-Durchlauf mit echtem TM-Lauf fehlt.
- **Visuelle Abnahme** von Bewegungswirkung und Wasserkontakt der Figuren.

## Sicherheits- und Aussagegrenzen

Die Verhaltensklassen sind Labels für kontrollierte synthetische Szenen, keine vollständige oder klinisch/operativ verlässliche Beschreibung realer Notlagen. Wellen, Pose, Sichtbarkeit und Bewegung werden variiert; es gibt keine universellen Pixel-, Frequenz- oder Zeit-Schwellen, die allein Ertrinken belegen. Ergebnisse dürfen nicht als reale Ertrinkungserkennung oder Grundlage für Rettungsentscheidungen dargestellt werden.

## Nutzung und Lizenzen

Forschung und Unterricht, nicht kommerziell — siehe [LICENSE.md](LICENSE.md). Figuren-Assets aus MPFB/MakeHuman (CC0); Inter-Schrift unter SIL OFL 1.1 (Lizenztext liegt bei); YOLOX-Gewichte werden nicht verteilt, sondern per SHA-256 geprüft geladen.
