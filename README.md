# Ocean Drowning Simulation

Projektplanung fuer eine synthetische 3D-Simulation von Personen im Meer und ein darauf trainiertes, zeitliches Klassifikationsmodell. Das Dokument beschreibt eine Forschungs-/Lehrdemo, kein einsatzfaehiges Rettungs- oder Alarmsystem.

## Stand und Auswertung

[Abschluss-Zwischenstand](docs/abschluss-zwischenstand.md): was geprüft ist, welche Grenzen gemessen sind und was offen bleibt. Die Review-Galerie zeigt alle 31 ausgewerteten Szenen mit Kennzahlen, Ausschnitten (Referenz grün, Detektion orange) und den beiden Messreihen. Sie wird lokal erzeugt (`outputs/` ist nicht versioniert) und ist statisch, also ohne Server nutzbar:

```bash
PYTHONPATH=src python scripts/build_review_gallery.py
# danach outputs/quality-v4/m2-autonomous/review-gallery/index.html im Browser öffnen

# einzelne Szene neu bewerten
PYTHONPATH=src python scripts/review_score.py "$EPISODE" "$RESULT" --output "$SCORE"
```

## Aktuelle Demo – drei feste Turmkameras und Teachable Machine

[Vorführpaket mit 17 Simulationen und YOLOX herunterladen](https://github.com/liamlangedev/ocean-drowning-sim-clean/releases/tag/strand-demo-v2). ZIP entpacken und im entpackten Ordner `python3 -m http.server 8091 --bind 127.0.0.1` starten. Die [Stranddemo](http://127.0.0.1:8091) zeigt alle Szenen und die drei synchronen Kameraperspektiven. Unter **Teachable Machine** stehen vier Beispielklassen und ein Download mit 96 Trainingsbildern bereit.

Lokal aus den Pilot-Artefakten bauen: `python3 scripts/build_station.py --output outputs/strand-demo`. Der Standardbau enthält acht Episoden. `--long-episode <Episodenordner>` ergänzt den längeren Rundblick. Die Demo nutzt den 720p-Pilot und den Teachable-Export unter `outputs/hd/`. Die Projektumgebung und ffmpeg werden für den Bau benötigt. Die drei Videos zeigen das Wasserband bei 1280×402 px. Die Bildanalyse blendet die sichtbaren Personenboxen ein und berechnet Positionen aus den ursprünglichen Kamerakoordinaten. Die Pilotepisoden zeigen gespeicherte Bildscores aus `outputs/hd/tracks.json`.

### Pipeline erklärt

[docs/pipeline.html](docs/pipeline.html) erklärt die komplette Kette in drei Gruppen (Erzeugen, Messen, Entscheiden) und elf Stufen: Flussdiagramm, je ein Schema pro Stufe, Tabelle aller Artefakte, die drei Betriebsarten, die Grenzen und ein Glossar. Die Seite ist statisch und folgt dem gemeinsamen Designsystem.

- Im Repository: `python3 -m http.server 8091 --bind 127.0.0.1` im Projektordner, dann [docs/pipeline.html](http://127.0.0.1:8091/docs/pipeline.html).
- In der gebauten Stranddemo: `pipeline.html` im Demo-Ordner, verlinkt in der Kopfzeile unter **Pipeline**.
- In der Wache und im Replay-Dashboard: `/pipeline.html` im jeweiligen lokalen Server.

### Oberfläche

Stranddemo, Wache und Replay-Dashboard nutzen dasselbe Designsystem unter `src/ocean_sim/ui`:

| Datei | Inhalt |
|---|---|
| `tokens.css` | Farben, Typografie, Abstände, Radien, Schatten, Bewegung |
| `base.css` | Reset, Layout, Komponenten (Karten, Buttons, Tabellen, Formulare, Medienbühne, Overlays) |
| `ui.js` | DOM- und Format-Helfer, wird als klassisches Skript geladen |
| `fonts/` | Inter Variable mit Lizenztext (SIL OFL 1.1) |

Die Stylesheets der drei Oberflächen (`station.css`, `review.css`, `style.css`) enthalten nur Seitenlayout und keine Farbwerte. `tests/test_ui.py` prüft das.

### Wache: eigenes Kameravideo sichten

Die Wache verarbeitet eine lokale MP4 (H.264, ohne Rotationsmetadaten) ohne begleitende Labels. YOLOX erkennt Personen im angegebenen Wasserbereich. Die Konsole zeigt gespeicherte Kamera-Tracks und erklärt einen Spurverlust. **Ansehen** springt zur letzten Sichtung; **Gesehen** und **Verwerfen** werden lokal in `actions.json` protokolliert. Es gibt keine automatische Alarmierung und keinen Live-Feed.

```bash
# Vorhandener 8-s-Simulationsclip; YOLOX-S-Gewichte und OpenCV wie unten.
.venv/bin/python scripts/watch_video.py analyze outputs/station/media/demo-long/C-M.mp4 \
  --zone 0,0,1,1 --synthetic --missing-seconds 1 --output outputs/watch-replay --serve

# Vorhandene Auswertung später erneut öffnen, ohne YOLO neu auszuführen:
.venv/bin/python scripts/watch_video.py serve outputs/watch-replay
```

Im Browser [127.0.0.1:8093](http://127.0.0.1:8093/) öffnen. Der Wasserbereich ist `x0,y0,x1,y1`, normiert auf 0–1. `0,0,1,1` passt nur, wenn bereits das Wasserband vorliegt. Die Sekunde im Beispiel ist eine **Vorführ-Einstellung**, kein einsatzgeeigneter Schwellwert. Der Originalclip bleibt an seinem Pfad (keine Kopie); fehlende, veränderte oder nicht lesbare Quellen werden als technischer Fehler angezeigt. `analyze` benötigt jeweils einen neuen Ausgabeordner; für das Replay bleibt die Auswertung vorab berechnet.

### Vision-Pipeline mit einem Befehl

```bash
uv sync --locked
uv pip install --python .venv/bin/python opencv-python-headless==4.12.0.88
# YOLOX-S-Gewichte (Download unten) als outputs/models/yolox.onnx ablegen
# oder beim Aufruf --weights /pfad/zum/modell.onnx übergeben.
.venv/bin/python scripts/run_vision.py --output outputs/vision-demo --replay
python3 -m http.server 8092 --bind 127.0.0.1 --directory outputs/vision-demo/replay
```

[Replay öffnen](http://127.0.0.1:8092). Standard: vier kleine, seed-feste Rastervorschauen, drei feste Kameras, Wasserband-PNGs mit Simulationslabels, YOLOX-S und Tracking je Kamera. `vision-report.json` enthält die Laufzeiten und einen Referenzvergleich, keinen Feldtest. Ohne `--replay` werden keine Videos erzeugt. Für die Blender-Variante `--engine cycles --blender <Pfad> --output <neuer Ordner>` wählen. Gleicher Aufruf mit gleichen Eingaben übernimmt fertige Frames, YOLO und Replay. Ein Replay mit geänderten Eingaben in einen neuen Ordner exportieren (`--replay-output`). Es wird kein Modell trainiert; der Teachable-Machine-Bildexport ist für den manuellen Zusatzversuch gedacht.

### Schneller Frame-Pfad ohne Videoexport

Aus dem Projektverzeichnis, nach `uv sync --locked`:

```bash
# Schnelle Vorschau zum Ausprobieren; für einen Blender-Pilot --engine cycles --blender <Pfad> statt --engine preview --small.
uv run --no-sync python -m ocean_sim.pipeline pilot --media-profile water-frames \
  --engine preview --small --count 4 --frames 16 --output outputs/fast-pilot

# Optional: YOLOX direkt auf den PNGs (OpenCV und Gewichte wie unten).
uv run --no-sync python scripts/station_yolo.py --dataset outputs/fast-pilot/dataset /pfad/zum/modell.onnx

# Nur für die Vorführung: 3 Replay-Streams pro Szene und interaktive Boxen.
uv run --no-sync python scripts/build_station.py --pilot outputs/fast-pilot/dataset \
  --teachable outputs/fast-pilot/teachable-machine --output outputs/fast-replay
```

Blender rendert das Wasserband direkt (1280×402 statt 1280×720 bei der Standardkonfiguration). PNGs, Labels und Kalibrierung bleiben die Quellen. Teachable Machine und ViViT lesen dieselben Frames; die degradierte **Bild**variante wird bei Bedarf erzeugt und hat keine H.264-Kompressionsstufe. Fertige Episoden und passende YOLO-Ergebnisse werden wiederverwendet. `episode replay` erzeugt alternativ ein einzelnes MP4, z. B. mit `--camera C-M --width 640 --output outputs/replay.mp4`. Der ältere Vollbildpfad (`--media-profile video`) bleibt für bestehende Datensätze, CI und das alte Debug-Dashboard verfügbar; für ein anderes Medienprofil einen neuen Ausgabeordner wählen.

### Zusätzliche Szenen und YOLOX

Die acht zusätzlichen Szenen zeigen eine bis acht Personen und zehn Bewegungsprofile. `PYTHONPATH=src python scripts/build_variants.py --output outputs/demo-variants` erzeugt die Rastervorschauen. Für Cycles dieselbe Konfiguration mit `--engine cycles --blender <Blender-Pfad>` verwenden. Beim Stationsbau `--variants outputs/demo-variants` ergänzen.

Die Ansicht **YOLO-Erkennung** zeigt vorab berechnete Personenboxen und daraus gebildete Tracks je Kamera. Für einen eigenen Lauf `opencv-python-headless==4.12.0.88` installieren und die [YOLOX-S-Gewichte](https://huggingface.co/opencv/object_detection_yolox/blob/78c368f74ce73ee28fc7a1be418a598c71b58b52/object_detection_yolox_2022nov.onnx) herunterladen. Das Skript prüft den SHA-256-Hash. Im Projektverzeichnis ausführen:

```bash
python scripts/station_yolo.py outputs/strand-demo /pfad/zum/modell.onnx
PYTHONPATH=src python scripts/station_tracks.py outputs/strand-demo
```

## Früherer Forschungspfad (archivierter Stand vom 2026-11-30)

Das frühere Forschungsziel war ein **Assistenzsystem für Rettungsschwimmer an festen Strandkameras**, gebaut auf **echten Daten** (zuerst [MOBDrone](https://zenodo.org/records/5996890), CC BY 4.0). Die Kette: Detektor → Tracker → Karte → erklärbare Hinweise → Konsole → Lernschleife, später eine Drohnen-Schnittstelle (nur Simulation). Der Mensch entscheidet immer. Plan: [docs/product-plan.md](docs/product-plan.md), Aufgaben: [ROADMAP.md](ROADMAP.md) Phasen 6–14. Bis zum Feldtest (14.3) gibt es keine Aussage zur realen Leistung am Strand.

### Echte Daten: MOBDrone

Lizenz, Prüfsummen und Befunde stehen in [docs/data-register.md](docs/data-register.md). Die Daten liegen nur lokal unter `outputs/real/`.

```bash
M=outputs/real/mobdrone; mkdir -p $M/videos
curl -L -C - -o $M/MOBDrone_videos.zip "https://zenodo.org/records/5996890/files/MOBDrone_videos.zip?download=1"   # 5,5 GB, MD5 250c19fd…
curl -L -o $M/annotations_person_coco_classes.json "https://zenodo.org/records/5996890/files/annotations_person_coco_classes.json?download=1"
unzip -j $M/MOBDrone_videos.zip -d $M/videos
uv run --no-sync python -m ocean_sim.real ingest --annotations $M/annotations_person_coco_classes.json --videos $M/videos --output $M/index
uv run --no-sync python -m ocean_sim.real validate $M/index --media
uv run --no-sync python -m ocean_sim.real sheet $M/index --output $M/contact-sheet.jpg
```

Zenodo drosselt zeitweise stark. `curl -C -` setzt einen Download fort.

Personendetektor auf echten Daten (ROADMAP 7.1): RT-DETRv2-r18, Apache-2.0, Revision gepinnt in `ocean_sim.detect`. Die Schwelle wird auf Val gewählt (Präzision ≥ 0,8) und auf Test berichtet:

```bash
uv run --no-sync python -m ocean_sim.detect $M/index --output $M/zeroshot-640   # --input-size 1280, --limit 8 für einen Smoke-Lauf
```

Der kurze Kaggle-Lernratenvergleich endete mit `CANCEL_ACKNOWLEDGED`. Die Demo verwendet ausschließlich Simulationen.

## Aktueller Stand (Simulationspfad, Phasen 0–5)

- Fokus: offenes Meer mit Wellen, wechselnder Sichtbarkeit, Gischt, Glanzlichtern und Kameraperspektiven von der Kueste.
- Training und Experimente: Google Colab; GPU-Typ und Laufzeit sind zur Laufzeit zu pruefen.
- Daten: primaer synthetisch. Echte Videos sind optional fuer qualitative Betrachtung, nicht Voraussetzung und nicht Teil des geplanten Trainings.
- 3D-Erstellung: Blender im headless CLI-Betrieb, Szenen und Episoden skriptgesteuert.
- Pflicht: mindestens ein vortrainiertes Open-Source-Modell wird auf dem synthetischen Projektdatensatz weitertrainiert (Fine-Tuning). Die bevorzugte Variante ist ein Video-Klassifikator mit eingefrorenem Backbone plus LoRA oder teilweise entfrorenen letzten Bloecken und projektspezifischem Klassifikationskopf. Die finale Modell-/Checkpoint-Wahl erfolgt anhand von Lizenz, Colab-Speicher und Modellkarten.
- Dashboard: kleines lokales Replay-/Debug-UI; nach Simulation, Dataset und Training.

**Umsetzungsstatus:** Der Branch `main` (früher `implementation/roadmap`) enthält die Pipeline vom Renderer bis zur Evaluation und zum Dashboard. Der lokale Raster-Vorschaupfad ist durchgetestet; den verbindlichen Stand der Blender-/Colab- und Modellabnahmen dokumentiert die [Roadmap](ROADMAP.md). Die Rasterdaten sind ausdrücklich keine Blender-Trainingsdaten.

## Schnellstart: Demo oder Pilot ohne Colab

Voraussetzungen: Python 3.11–3.13, `uv`, `ffmpeg` (mit `libx264`) und `ffprobe`. Aus dem Repository-Stamm:

```bash
uv sync --locked
uv run --no-sync python -m unittest discover -s tests -v
uv run --no-sync python -m ocean_sim.pipeline demo --engine preview --output outputs/demo-preview
uv run --no-sync python -m ocean_sim.dashboard outputs/demo-preview
```

Das Replay läuft auf <http://127.0.0.1:8080>. Es braucht weder Modelle noch Training. Konfiguration: [`configs/scene_defaults.json`](configs/scene_defaults.json). Die stilisierten Akteure und Hintergründe sind vollständig prozedural, ohne externe Assets. `preview` ist nur für den schnellen Funktionstest.

## Blender-Pilot und Teachable Machine

Für die neue, noch nicht abgenommene Rig-/Wasser-Qualitätsprobe siehe [V4-Renderabnahme](docs/render-quality-v4.md). Der normale Pilot verwendet weiterhin das bisherige Renderprofil.

```bash
BLENDER="$(uv run --no-sync python -m ocean_sim.install_blender)"
uv run --no-sync python -m ocean_sim.pipeline demo --blender "$BLENDER" --output outputs/demo
uv run --no-sync python -m ocean_sim.pipeline pilot --blender "$BLENDER" \
  --count 8 --frames 24 --samples 8 --output outputs/pilot
uv run --no-sync python -m ocean_sim.dashboard outputs/pilot/dataset
```

Visuelle Abnahme: `uv run --no-sync python -m ocean_sim.contact_sheet outputs/pilot/dataset --output outputs/pilot/contact-sheet.jpg` zeigt das Mittelbild jeder Episode als Original und mit GT-Overlay. Blender nutzt standardmäßig alle Kerne; `OCEAN_BLENDER_THREADS=4` begrenzt das.

Der Standard rendert **1280×720**. Im Replay bleibt das ganze Bild; für Training und Teachable Machine wird zunächst auf das untere Wasserband (56 % der Bildhöhe) begrenzt und dann um die Person mit Wellenkontext zugeschnitten. `--small` ist nur der schnellere Regressionstest. In GitHub Actions erzeugt `hd_pilot=true` den vollständigen 720p-Pilot geshardet auf acht Runnern (Artefakt `hd-pilot` inklusive Kontaktbogen und Teachable-Machine-Export); `model=true` trainiert anschließend darauf.

`outputs/pilot/teachable-machine/TRAIN-ONLY.zip` enthält ausschließlich Trainingsbilder. Im gleichen Exportordner liegen getrennte Val/Test-Bilder, CSV-Vorlagen und das Vorschauraster. [Anleitung für Training, Export und Auswertung](docs/teachable-machine.md). Teachable Machine ist nur die manuelle Einzelbildbaseline. [Dateien, Labels und Split-Regeln](docs/data-schema.md).

`python -m ocean_sim.dataset build --help` erklärt deterministische Shards und Resume; mehr als acht Episoden erst nach visueller Pilotfreigabe und Modell-Smoke. Auf GitHub stehen die CI-Artefakte im jeweiligen [Workflow-Lauf](https://github.com/liamlangedev/ocean-drowning-sim/actions/workflows/pipeline.yml), wenn dieser erfolgreich gerendert hat; Daten und Gewichte bleiben aus der Git-Historie.

## Video-Training und Ablationen

Auf T4 `uv sync --locked --extra ml` verwenden. Für CPU-only unter Linux x86-64/Python 3.12 kann alternativ der Pfad aus [pipeline.yml](.github/workflows/pipeline.yml) benutzt werden.

```bash
uv run --no-sync python -m ocean_sim.model_smoke
run() { uv run --no-sync python -m ocean_sim.train outputs/pilot/dataset --batch 2 "$@"; }
run --mode frozen --epochs 2 --output outputs/frozen
run --mode finetune --epochs 1 --output outputs/finetune
run --mode finetune --epochs 3 --resume --output outputs/finetune
run --mode fusion --epochs 3 --output outputs/fusion
run --mode finetune --train-condition low_variation --epochs 3 --output outputs/low-variation
uv run --no-sync python -m ocean_sim.ablate outputs/pilot/dataset \
  outputs/{frozen,finetune,fusion,low-variation}/results.json --output outputs/ablation
uv run --no-sync python -m ocean_sim.dashboard outputs/pilot/dataset --results outputs/finetune/results.json
```

Der ViViT-Checkpoint ist separat dokumentiert ([Lizenz und Revision](docs/decisions.md)). Val und Test werden getrennt gespeichert; die GT-Kinematik ist keine aus dem Video geschätzte 3D-Bewegung. Pilotmetriken sind technische Tests, keine belastbare Studie.

## Phase 0 und Colab

Lokal unter Linux x86-64 mit Python 3.11–3.13 und `uv` (Notebook: 0.13.9):

```bash
uv sync --locked
uv run --no-sync python -m ocean_sim.preflight
uv run --no-sync python -m unittest discover -s tests -v
BLENDER="$(uv run --no-sync python -m ocean_sim.install_blender)"
uv run --no-sync python -m ocean_sim.render_smoke --blender "$BLENDER"
```

Der Installer holt [Blender 4.5.3](https://download.blender.org/release/Blender4.5/) von der offiziellen Distribution und prüft SHA-256. Der Render-Smoke nutzt **Cycles/CPU** (keine CUDA-GPU erforderlich). Alternativ `--engine eevee` in einer Runtime mit funktionierendem EGL/Grafiktreiber; bei EGL-Fehlern oder GPU-Problemen wieder `--engine cycles` verwenden. Nachweise liegen unter `outputs/` und werden nicht eingecheckt.

Für Colab das fertige Notebook [`notebooks/colab_pipeline.ipynb`](notebooks/colab_pipeline.ipynb) über **Upload notebook** öffnen. Solange der Branch nur lokal vorliegt, aus dem Repo-Stamm das Quellarchiv erzeugen und beim Start einmal hochladen:

```bash
mkdir -p outputs
zip -q -r outputs/phase0-src.zip README.md pyproject.toml uv.lock notebooks configs docs scripts src tests \
  -x '*/__pycache__/*' '*.pyc' '*/ocean_drowning_sim.egg-info/*'
```

In Colab **Runtime → Run all**. `GIT_REF` funktioniert nur, wenn die Runtime Lesezugriff aufs Repository hat. Das GitHub-Repository ist privat; der ZIP-Weg braucht keine GitHub-Zugangsdaten in Colab. Preflight und Blender auf **CPU**, den optionalen ViViT-Smoke (`RUN_MODEL_SMOKE=True`) bevorzugt auf **T4** ausführen. Der PyTorch-Smoke nutzt CUDA oder CPU, nicht TPU; eine v5e-1 wäre ein eigener XLA-Pfad. Eine A100 wird nicht vorausgesetzt. Ein erfolgreicher Modell-Smoke ist noch kein Fine-Tuning auf Projektdaten.

## Dokumente

- [Technischer Masterplan](PLAN.md): Ziele, Systemarchitektur, Daten, Modelltraining und Experimente.
- [Umsetzungspfad](ROADMAP.md): sequenzielle Aufgaben, Gates, Abnahmekriterien, Status und Nachweise. Diese Checkliste wird bei jeder Implementierungssession aktualisiert.
- [Agentenanweisungen](AGENTS.md): verpflichtende Regeln fuer Coding-Agenten, insbesondere Reihenfolge und Pflege des Umsetzungspfads.
- [Kamera- und Triangulationssetup](docs/camera-triangulation.md): kompaktes, kalibrierbares Mehrkamera-Layout fuer die simulierte Kueste und dessen Grenzen.
- [Entscheidungen und offene Punkte](docs/decisions.md): feststehende Annahmen und spaeter zu klaerende Parameter.

## Sicherheits- und Aussagegrenzen

Die Verhaltensklassen sind Labels fuer kontrollierte synthetische Szenen, keine vollstaendige oder klinisch/operativ verlaessliche Beschreibung realer Notlagen. Wellen, Pose, Sichtbarkeit und Bewegung werden variiert; es gibt keine universellen Pixel-, Frequenz- oder Zeit-Schwellen, die allein Ertrinken belegen. Ergebnisse duerfen nicht als reale Ertrinkungserkennung oder Grundlage fuer Rettungsentscheidungen dargestellt werden.
