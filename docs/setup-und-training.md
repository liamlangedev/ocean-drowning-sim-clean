# Setup, Treiberpfade und Training

Ausgelagert aus der README: alles, was über den Schnellstart hinausgeht. Für den aktuellen Stand zuerst [Abschluss-Zwischenstand](abschluss-zwischenstand.md) lesen.

## Voraussetzungen

Python 3.11–3.13, [`uv`](https://docs.astral.sh/uv/), `ffmpeg` (mit `libx264`) und `ffprobe`. Blender wird bei Bedarf vom Projekt selbst geladen und per SHA-256 geprüft.

```bash
uv sync --locked
uv run --no-sync python -m ocean_sim.preflight
uv run --no-sync python -m unittest discover -s tests -v
BLENDER="$(uv run --no-sync python -m ocean_sim.install_blender)"
uv run --no-sync python -m ocean_sim.render_smoke --blender "$BLENDER"
```

Der Render-Smoke nutzt **Cycles/CPU** (keine CUDA-GPU erforderlich). Alternativ `--engine eevee` in einer Runtime mit funktionierendem EGL/Grafiktreiber; bei EGL-Fehlern wieder `--engine cycles` verwenden. Nachweise liegen unter `outputs/` und werden nicht eingecheckt.

## Demo und Pilot ohne Colab

```bash
uv run --no-sync python -m ocean_sim.pipeline demo --engine preview --output outputs/demo-preview
uv run --no-sync python -m ocean_sim.dashboard outputs/demo-preview
```

Replay auf <http://127.0.0.1:8080>. Braucht weder Modelle noch Training. Konfiguration: [`configs/scene_defaults.json`](../configs/scene_defaults.json). Die stilisierten Akteure und Hintergründe sind vollständig prozedural, ohne externe Assets; `preview` ist nur der schnelle Funktionstest.

Blender-Pilot:

```bash
BLENDER="$(uv run --no-sync python -m ocean_sim.install_blender)"
uv run --no-sync python -m ocean_sim.pipeline pilot --blender "$BLENDER" \
  --count 8 --frames 24 --samples 8 --output outputs/pilot
uv run --no-sync python -m ocean_sim.dashboard outputs/pilot/dataset
```

Visuelle Abnahme: `uv run --no-sync python -m ocean_sim.contact_sheet outputs/pilot/dataset --output outputs/pilot/contact-sheet.jpg` zeigt das Mittelbild jeder Episode als Original und mit GT-Overlay. Blender nutzt standardmäßig alle Kerne; `OCEAN_BLENDER_THREADS=4` begrenzt das.

Der Standard rendert **1280×720**. Im Replay bleibt das ganze Bild; für Training und Teachable Machine wird zunächst auf das untere Wasserband begrenzt und dann um die Person mit Wellenkontext zugeschnitten. `--small` ist nur der schnellere Regressionstest. In GitHub Actions erzeugt `hd_pilot=true` den vollständigen 720p-Pilot geshardet auf acht Runnern.

`outputs/pilot/teachable-machine/TRAIN-ONLY.zip` enthält ausschließlich Trainingsbilder. Im gleichen Exportordner liegen getrennte Val/Test-Bilder, CSV-Vorlagen und das Vorschauraster ([Anleitung](teachable-machine.md), [Dateien und Split-Regeln](data-schema.md)). `python -m ocean_sim.dataset build --help` erklärt deterministische Shards und Resume; mehr als acht Episoden erst nach visueller Pilotfreigabe.

## Frame-Pfad ohne Videoexport

```bash
uv run --no-sync python -m ocean_sim.pipeline pilot --media-profile water-frames \
  --engine preview --small --count 4 --frames 16 --output outputs/fast-pilot
uv run --no-sync python scripts/station_yolo.py --dataset outputs/fast-pilot/dataset /pfad/zum/modell.onnx
uv run --no-sync python scripts/build_station.py --pilot outputs/fast-pilot/dataset \
  --teachable outputs/fast-pilot/teachable-machine --output outputs/fast-replay
```

Blender rendert das Wasserband direkt (1280×402 statt 1280×720). PNGs, Labels und Kalibrierung bleiben die Quellen. Fertige Episoden und passende YOLO-Ergebnisse werden wiederverwendet. `episode replay` erzeugt alternativ ein einzelnes MP4. Der ältere Vollbildpfad (`--media-profile video`) bleibt für bestehende Datensätze und CI verfügbar.

## Wache: eigenes Kameravideo sichten

Die Wache verarbeitet eine lokale MP4 (H.264, ohne Rotationsmetadaten) ohne Labels. YOLOX erkennt Personen im angegebenen Wasserbereich; die Konsole zeigt Kamera-Tracks und erklärt einen Spurverlust. **Ansehen**, **Gesehen** und **Verwerfen** werden lokal in `actions.json` protokolliert. Keine automatische Alarmierung, kein Live-Feed.

```bash
.venv/bin/python scripts/watch_video.py analyze outputs/station/media/demo-long/C-M.mp4 \
  --zone 0,0,1,1 --synthetic --missing-seconds 1 --output outputs/watch-replay --serve
.venv/bin/python scripts/watch_video.py serve outputs/watch-replay
```

Der Wasserbereich ist `x0,y0,x1,y1`, normiert auf 0–1. Die Sekunde im Beispiel ist eine **Vorführ-Einstellung**, kein einsatzgeeigneter Schwellwert.

## Weitere Szenen und YOLOX

```bash
PYTHONPATH=src python scripts/build_variants.py --output outputs/demo-variants
python scripts/station_yolo.py outputs/strand-demo /pfad/zum/modell.onnx
PYTHONPATH=src python scripts/station_tracks.py outputs/strand-demo
```

Die acht Zusatzszenen zeigen eine bis acht Personen und zehn Bewegungsprofile. YOLOX-S-Gewichte: [opencv/object_detection_yolox](https://huggingface.co/opencv/object_detection_yolox/blob/78c368f74ce73ee28fc7a1be418a598c71b58b52/object_detection_yolox_2022nov.onnx) (Apache-2.0), SHA-256 `c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063`. Das Skript prüft den Hash.

## Echte Daten: MOBDrone (archivierter Forschungspfad)

Früheres Ziel war ein Assistenzsystem auf **echten Daten** ([MOBDrone](https://zenodo.org/records/5996890), CC BY 4.0). Der Pfad ist dokumentiert, aber nicht der aktuelle Schwerpunkt: Plan [product-plan.md](product-plan.md), Aufgaben [ROADMAP.md](../ROADMAP.md) Phasen 6–14. Lizenz, Prüfsummen und Befunde: [data-register.md](data-register.md). Daten liegen nur lokal unter `outputs/real/`.

```bash
M=outputs/real/mobdrone; mkdir -p $M/videos
curl -L -C - -o $M/MOBDrone_videos.zip "https://zenodo.org/records/5996890/files/MOBDrone_videos.zip?download=1"   # 5,5 GB
curl -L -o $M/annotations_person_coco_classes.json "https://zenodo.org/records/5996890/files/annotations_person_coco_classes.json?download=1"
unzip -j $M/MOBDrone_videos.zip -d $M/videos
uv run --no-sync python -m ocean_sim.real ingest --annotations $M/annotations_person_coco_classes.json --videos $M/videos --output $M/index
uv run --no-sync python -m ocean_sim.real validate $M/index --media
uv run --no-sync python -m ocean_sim.detect $M/index --output $M/zeroshot-640
```

Personendetektor auf echten Daten: RT-DETRv2-r18, Apache-2.0, Revision gepinnt in `ocean_sim.detect`. Die Schwelle wird auf Val gewählt (Präzision ≥ 0,8) und auf Test berichtet. Zenodo drosselt zeitweise stark; `curl -C -` setzt einen Download fort.

## Video-Training und Ablationen

Auf T4 `uv sync --locked --extra ml` verwenden.

```bash
uv run --no-sync python -m ocean_sim.model_smoke
run() { uv run --no-sync python -m ocean_sim.train outputs/pilot/dataset --batch 2 "$@"; }
run --mode frozen --epochs 2 --output outputs/frozen
run --mode finetune --epochs 1 --output outputs/finetune
run --mode finetune --epochs 3 --resume --output outputs/finetune
run --mode fusion --epochs 3 --output outputs/fusion
uv run --no-sync python -m ocean_sim.ablate outputs/pilot/dataset \
  outputs/{frozen,finetune,fusion}/results.json --output outputs/ablation
uv run --no-sync python -m ocean_sim.dashboard outputs/pilot/dataset --results outputs/finetune/results.json
```

Der ViViT-Checkpoint ist separat dokumentiert ([Lizenz und Revision](decisions.md)). Val und Test werden getrennt gespeichert; die GT-Kinematik ist keine aus dem Video geschätzte 3D-Bewegung. Pilotmetriken sind technische Tests, keine belastbare Studie.

## Colab

Notebook [`notebooks/colab_pipeline.ipynb`](../notebooks/colab_pipeline.ipynb) über **Upload notebook** öffnen, dann **Runtime → Run all**. Preflight und Blender auf **CPU**, den optionalen ViViT-Smoke (`RUN_MODEL_SMOKE=True`) auf **T4**. Eine A100 wird nicht vorausgesetzt; PyTorch nutzt CUDA oder CPU, nicht TPU.

Quellarchiv für den Upload:

```bash
mkdir -p outputs
zip -q -r outputs/phase0-src.zip README.md pyproject.toml uv.lock notebooks configs docs scripts src tests \
  -x '*/__pycache__/*' '*.pyc' '*/ocean_drowning_sim.egg-info/*'
```

`GIT_REF` funktioniert nur bei Lesezugriff der Runtime aufs Repository; der ZIP-Weg braucht keine Zugangsdaten. Ein erfolgreicher Modell-Smoke ist noch kein Fine-Tuning auf Projektdaten.
