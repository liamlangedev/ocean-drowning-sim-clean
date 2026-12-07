# Umsetzungspfad

Dies ist die operative Checkliste des Projekts. Aufgaben werden der Reihe nach abgearbeitet. Eine Aufgabe gilt erst als erledigt, wenn ihr Abnahmekriterium erfuellt und der Nachweis unten eingetragen ist.

## Statuslegende

- `[ ]` Nicht begonnen
- `[-]` In Arbeit
- `[x]` Erledigt und verifiziert
- `[!]` Blockiert; Grund und benoetigte Entscheidung eintragen

**Aktueller Projektstatus** (2026-12-07). Der veröffentlichte V4-Stand rendert mit MPFB-Rig. Lokal liegt der neue M1-Nahvergleich mit gepackten MPFB-Hautmasken und separat geriggter Schwimmbekleidung und der kalibrierte Dreikamera-Vergleich vor. Alle 36 Bilder des neuen Rezepts sind dekodiert und validiert. Haut und Schwimmbekleidung sind vom Nutzer optisch freigegeben; die M1-Gesamtabnahme bleibt offen. Die isolierte Staging-Fassung mit der neuen Optik bestand 134 Tests einschließlich Blender/MPFB. Die bisherigen YOLOX-Proben lieferten Detektionen, aber keine frisch bestätigten Spuren und keine Triangulation. Keine neue Großproduktion, kein Training und keine Realwelt-Validierung.

### Abschluss-Zwischenstand (2026-12-07)

- `[x]` Review-Auswertung und Galerie: 31 Szenen gegen Simulatorreferenzen bewertet, Median-Recall 40 % über die 23 Review-Szenen, 137 Weltpositionen (59 trianguliert), triangulierter Median-Fehler 0,028–0,166 m in den fünf besten Szenen. Nachweis: `docs/abschluss-zwischenstand.md`, `docs/m2-review-scenes.md`, `scripts/review_score.py`, `scripts/build_review_gallery.py`, `outputs/quality-v4/m2-autonomous/review-gallery/`.
- `[x]` Ein-Kamera-Betrieb: `camera.names` erlaubt 1–3 Kameras je Szene; Runtime-Manifest akzeptiert eine Teilmenge. Erkennungsserien kosten ein Drittel der Renderzeit (36–80 s statt 110–325 s). Nachweis: `tests/test_camera_subset.py`, `docs/runtime-schema.md`.

### V4 main-only implementation status
- `[x]` M0.1–M0.3: Main-/Remote-Prüfung, Recovery-Archiv, Fast-Forward-Migration. Nachweis: `def546c`, Archiv `evidence-before-v4-20261207-031847.tar.gz`, SHA-256 `b828ca775fe0f602a18b3676dd769c53b386e7903f7297059f112c486b3c9120`.
- `[x]` M0.4: dirty Evidence-Arbeit kontrolliert übernommen; ursprüngliche tracked/untracked Patches unter `seewacht-recovery/` erhalten. Nachweis: Patches SHA-256 `5ff322593ca8e77f2d31196334cedb43b5be9428a4f7c14ab22f77b59280f226` und `f57629b3232af36531080fdd2e93a795534ffaa0aba23161e9bed596703a047f`.
- `[x]` M0.5: reproduzierbare `inference`-Abhängigkeit und Runtime-Dokumentation begonnen. Nachweis: `pyproject.toml`, `uv.lock`, `docs/runtime-schema.md`.
- `[x]` M2.1–M2.3: Runtimevertrag, Ground-Truth-Key-Sperre, Zeit-/Hash-/Kalibrierungsprüfung. Nachweis: `tests/test_runtime_contracts.py`, 6 Tests.
- `[x]` M2.5: synchronisierte Bildquelle. Nachweis: `src/ocean_sim/runtime/source.py`, `tests/test_runtime_source.py`, 3 Tests.
- `[x]` M2.6–M3.4: kanonischer YOLOX-Adapter inkl. Legacy-Reexport, CLI, getrennte Kameratracker, Kalibrierung, monotone Zeit, Zuordnungs-/World-ID-Gates und Ground-Truth-Isolation getestet. Sieben unabhängige Review-Szenen gegen Simulatorreferenzen ausgewertet ([Zahlen](docs/m2-review-scenes.md)): Recall 0,00–0,81 bei IoU 0,3, triangulierte Positionen in vier Szenen mit 0,056–0,395 m Median-Fehler; 256-px-Ausschnitte sind durchgängig beste Wahl. Wiederholung auf separater Szene damit erbracht; offene Grenze siehe nächster Punkt. Fusion erhält nur frisch bestätigte Spuren. [Auflösungs- und Ausschnittprobe](docs/m2-detector-probe.md): erste echte Detektor-Triangulation in 3 aufeinanderfolgenden Frames für dieselbe Person (2 bzw. 3 Kameras), bei 1280 px nativ, 256-px-Ausschnitten und unveränderten Schwellen. Wiederholung auf separater Szene und schwierige Mehrpersonen-/Geometriefälle offen; Diagnoseclip ist keine allgemeine Abnahme.
- `[x]` M2.4: self-contained Runtime-Exporter ohne Truth-Dateien. Nachweis: `scripts/export_runtime.py`, `src/ocean_sim/runtime/exporter.py`, 2 Exporttests.
- `[x]` M4.1–M4.2: labelnamensbasierter Klassifikatorvertrag, explizite TM-Scoreaggregation und beobachtete, konsekutive Trackfenster. Nachweis: `src/ocean_sim/runtime/classifiers.py`, `src/ocean_sim/runtime/windows.py`, Klassifikator-/Fenstertests.
- `[x]` M5.1–M5.3: technische Fehler getrennt von Trackverlust, erklärbare Modellbeobachtung und atomar abgelegte Run-/Entscheidungsdaten. Nachweis: `src/ocean_sim/runtime/events.py`, `src/ocean_sim/runtime/storage.py`, Event-/Storage-Tests.
- `[-]` Runtime-Orchestrator und TM-Brücke: **in Arbeit** — `runtime/assist.py`, `tm_worker.py`, `runtime/assist_web/`; API-Tests und Test-Backend-Pipeline. Wheel in frischer Umgebung mit vorgeladener Pillow-Abhängigkeit offline installiert; Startseite, Skript und Design-Tokens liefern HTTP 200 ohne Checkout-Import. Echte Browser-Bedienabnahme und echter TM-Exportlauf fehlen.
- `[x]` M2/M3-Audit: degenerierte und nicht orthogonale Kamerabasis wird abgewiesen; das getestete inkonsistente Kamera-Paar wird nicht trianguliert. Nachweis: `test_runtime_calibration.py`, `test_world_association.py`.
- `[!]` Erkennungsgrenze für Schwimmer: Ein kraulender Schwimmer zeigt nur einen etwa 8 px hohen Kopfstreifen. Messreihe mit einer Kamera und ROI 1,5–6,0 m ergibt konstant 8 px Höhe, 1–4 Detektionen je 16 Zeitpunkte und besten Score 0,39 — keine bestätigte Spur, keine Weltposition ([Messreihe](docs/m2-review-scenes.md#messreihe-hilft-nähe-envelope-c1)). Nähe hilft nicht. Benötigte Entscheidung: (a) als dokumentierte Grenze akzeptieren und nur Zustände mit sichtbarem Oberkörper bewerten, (b) eigenen Detektor auf dieser Domäne trainieren (setzt validiertes privates Dataset voraus), oder (c) Kamerageometrie steiler stellen und neu kalibrieren.
- `[!]` Model B und echter Model A Exportlauf: kein ladbarer ViViT-Finetune-Checkpoint und kein TM-Export (`model.json`, Metadaten, Gewichts-Shards) im untersuchten Projektbestand. Reports/Trainingsevidenz ersetzen keine Gewichte.
- `[-]` Nächster Integrationsblock: tatsächlicher YOLOX- und TM-Lauf auf akzeptiertem Runtime-Paket, B-Checkpoint-Loader und visueller Bedienprüfung.
- `[x]` M1.1/M1.2: [Abnahmebogen](docs/render-quality-v4.md) mit historischer Referenz angelegt; isoliertes MPFB-/MakeHuman-Setup und kleine Proben ausdrücklich freigegeben. Keine größere Produktion vor M1.12.
- `[x]` M1.4/M1.5: echter MPFB-Export mit Blender 4.5.3 und unabhängiger Assetprüfung (`outputs/assets/human-v4/{provenance,inspection}.json`): CC0-Basismesh mit `game_engine`-Rig, 1,659 m, 13.380 ausgewertete Vertices, gebundene Gewichte, alle Pflichtbones, keine externen Texturen. Opt-in-Test `test_human_asset_blender.py` bestanden.
- `[x]` M1.3/M1.6–M1.9: geprüfte lokale Asset-Registry, separates Render-Rezept mit Prüfsummen, Kopfanker und unabhängige Rig-Daten, vier SLERP-Profile, Labels aus deformierten Oberflächenstichproben. Nachweise: `tests/test_render_*.py`, `tests/test_motion.py`, `tests/blender_human_checks.py` sowie validierte V4-Episode. Kein Pixelmasken-Nachweis.
- `[-]` M1.8/M1.10: zweite opt-in Coastal-Probe: MPFB-Rig und Blender-Nodes bleiben; korrigierte Körperraum-Zyklen und Gischt aus tatsächlicher Handpose und Wellenoberfläche. Blender-Regression und gematchter Vorher/Nachher-Clip bestanden; keine optische Freigabe. Unter unveränderten YOLOX-Einstellungen 23 → 15 Detektionen, beide ohne bestätigte Spuren. Nachweis: `docs/render-quality-v4.md`, `outputs/quality-v4/coastal-review/`.
- `[x]` M1.11: begrenzter Renderlauf `outputs/quality-v4/v4-probe` mit 3 Kameras × 12 Frames, Vergleichs-Stills, Referenzcrops und drei synchronisierten Clips in `outputs/quality-v4/review`. Separater 2-Frame-Render mit verifiziertem Resume und getesteter Timeout-Bereinigung.
- `[-]` M1.12: Native Nahansicht und kalibrierter Dreikamera-Vergleich `outputs/quality-v4/m1-water-review/review/` liegen vor; 12 × 3 Bilder vollständig dekodiert und validiert. Nutzer hat die Figurenoptik (Haut und Schwimmbekleidung) für den geprüften Kandidaten [freigegeben](docs/render-quality-v4.md#m1-abnahmekandidat-uv-haut-und-separate-schwimmbekleidung). Bewegungswirkung, Wasserkontakt und Eignung der Modellcrops bleiben offen. Keine neue Dataset-Produktion und kein Training. Dirty Ausgangsstand als `seewacht-recovery/before-m1-20261207-154841.tar.gz` erhalten.
  - Optionaler Kaggle-Pfad: [Offline-Paket und Prüfung der Dataset-Sichtbarkeit](docs/render-quality-v4.md#optionale-kaggle-gpu-qualitätsprobe) verifiziert. Kein Asset-Upload oder V4-GPU-Lauf. Die native Vergleichsfolge in 1280 px wurde auf dem Tower mit Cycles gerendert, nicht auf dem Laptop.

**Erkennungsdemo (in Arbeit, 2026-12-07):** Synthetische Positiv- und Kontrollclips, reproduzierbare YOLOX-Spuren und getrennte Video-Klassifikation auf dem UI-Rework. Keine Notfalldiagnose und keine Änderung an der bisherigen Veröffentlichung.

## Lokale Zuverlässigkeit (Nutzerpriorität 2026-12-07)

- Status: `[x]`
- Aufgabe: Ohne Training oder große Renderläufe konkrete Fehler in Konfigurationsprüfung und JSON-Speicherung reproduzieren und mit Regressionstests beheben. Bestehende uncommittete Erkennungsdemo unverändert erhalten.
- Abnahme: Ungültige JSON-Wurzelwerte melden `ValueError`; parallele Schreibvorgänge verwenden getrennte temporäre Dateien; Fehler beim Speichern beschädigen kein vorhandenes JSON. Tests ohne Modell-/Netzwerkzugriff.
- Nachweis: Baseline 49 Tests; nach zwei zuerst reproduzierten Fehlern sechs neue Regressionstests in `tests/test_config.py`, vollständige Suite mit 55 Tests bestanden (`OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONPATH=src /home/lilat320/Schreibtisch/ocean-drowning-sim/.venv/bin/python -m unittest discover -s tests -q`). Zusätzlich 100 konkurrierende Speichervorgänge auf vier Threads: gültiges JSON, keine temporären Restdateien. Kein Training oder großer Renderlauf.

## Phase 0: Colab und Repository vorbereiten

### 0.1 Runtime-Preflight
- Status: `[-]`
- Aufgabe: Colab-Notebook prueft Python-Version, GPU/VRAM, RAM, freien Speicher, Blender-Verfuegbarkeit und Session-Laufzeitbedingungen.
- Abnahme: Preflight laeuft in einer frischen Colab-Runtime, gibt ein lesbares Environment-Manifest aus und funktioniert auch ohne GPU mit klarer Warnung.
- Nachweis: `uv run --no-sync python -m ocean_sim.preflight` schrieb lokal `outputs/environment.json` (Python 3.12.3, 15.35 GiB RAM, 53.33 GiB frei, CPU-Warnung). Vier lokale Tests bestanden; `notebooks/colab_pipeline.ipynb` ist in Colab geöffnet. Ausführung in frischer Colab-Runtime noch offen.

### 0.2 Minimaler Projekt- und Abhaengigkeitsrahmen
- Status: `[x]`
- Aufgabe: Repo-Struktur, gepinnte Python-Abhaengigkeiten, Ignore-Regeln fuer grosse generierte Daten und dokumentierte Setup-Schritte festlegen.
- Abnahme: Frische Runtime kann Abhaengigkeiten installieren; keine Videos, Gewichte oder generierten Datasets werden versehentlich committet.
- Nachweis: `UV_PROJECT_ENVIRONMENT=outputs/phase0-verify-env uv sync --locked` installierte das Projekt und Pillow 12.2.0 in einer neuen lokalen Umgebung. `git check-ignore outputs/a.mp4 checkpoints/a.pt datasets/a.json` bestätigte die Ignore-Regeln. Setup in `README.md`.

### 0.3 Blender-Render-Smoke-Test
- Status: `[-]`
- Aufgabe: Offizielle/headless Blender-Distribution in Colab pruefen und eine Szene mit Kamera als Bild rendern.
- Abnahme: Script laeuft ohne GUI; Blender-Version und Render-Backend sind geloggt; Bilddatei ist nicht leer und kann gelesen werden. CPU/EEVEE-Fallback ist dokumentiert, falls GPU-Rendering nicht funktioniert.
- Nachweis: [GitHub Actions 46439675729](https://github.com/liamlangedev/ocean-drowning-sim/actions/runs/46439675729), `blender-evidence`: offizielles Blender 4.5.3, Cycles/CPU, dekodiertes PNG. Colab-spezifische Ausführung noch offen.

### 0.4 Modell-Fit-Smoke-Test
- Status: `[x]`
- Aufgabe: Lizenz- und Zugriffskandidaten fuer ein vortrainiertes Video-Modell pruefen; einen minimalen Forward- und Backward-Pass mit geplanter Eingabeform ausfuehren.
- Abnahme: Modell/Checkpoint-ID, Lizenzquelle, VRAM-Verbrauch und Laufzeit sind dokumentiert; ein Trainingsschritt laeuft auf der verfuegbaren Runtime.
- Nachweis: GitHub Actions 46439675729, Artefakt `model-metrics/model-smoke.json`: ViViT, Input `1×16×3×112×112`, CPU, Schritt 1.308 s, insgesamt 6.137 s; Backbone-Tensor aktualisiert. Kein VRAM auf CPU; T4-Messung separat offen. Lizenzquelle, Revision und SHA-256 stehen im Bericht.

**Gate 0:** Phase 1 startet erst, wenn 0.1 und 0.3 bestanden sind. Modellkandidat muss vor Datensatz-Grossplanung mindestens den Schritt 0.4 bestehen. **Betreiber-Ausnahme:** Lokaler Pipelinebau und technische Smoke-Tests dürfen vor der Colab-Abnahme beginnen; kein Nachweis wird dadurch ersetzt.

## Phase 1: Deterministische Physik und Szenenparameter

### 1.1 Konfigurationsschema
- Status: `[x]`
- Aufgabe: Versioniertes Schema fuer Seeds, Wellen, Akteure, Kameras, Licht, FPS, Dauer und Sensorvariationen erstellen.
- Abnahme: Beispielkonfiguration validiert; unbekannte/ungueltige Werte erzeugen hilfreiche Fehler; gleiche Konfiguration und Seed ergeben gleiche Parameter.
- Nachweis: `tests/test_physics.py::test_schema`, Beispiel `configs/scene_defaults.json`.

### 1.2 Wellenfeld
- Status: `[x]`
- Aufgabe: Kleine Python-Implementierung eines parametrisierten, mehrkomponentigen Wellenfelds mit Hoehe, Position und lokaler Normale.
- Abnahme: Unit-Tests fuer Endlichkeit, deterministische Seeds und erwartete Bounds; Visualisierung von Hoehe/Profil fuer mehrere Zeitpunkte.
- Nachweis: `test_wave_bounds_and_normal`; `python -m ocean_sim.wave_plot` schrieb `outputs/wave-profiles.png` mit vier Zeitständen.

### 1.3 Akteurszustandsmaschinen
- Status: `[x]`
- Aufgabe: Vier klar als synthetische Labels definierte Bewegungszustaende mit variierenden Verlaeufen modellieren.
- Abnahme: Tests fuer Position, Geschwindigkeit, Orientierung, Uebergaenge und Reproduzierbarkeit; Wellenbewegung wirkt auch auf sichere Vergleichsklassen.
- Nachweis: `test_all_actors_and_transitions` prüft alle vier Klassen einschließlich Wellenheave und Wiederholung.

### 1.4 Projektions- und Geometrietests
- Status: `[x]`
- Aufgabe: Kameraprojektion und Welt-zu-Bild-Transformation isoliert testen, einschliesslich der geplanten drei Kameraansichten.
- Abnahme: Bekannte Testpunkte projizieren sich reproduzierbar; Test misst Projektionsfehler und prueft Bildrand/ROI. Simulator-Ground-Truth ist klar von Schaetzungen markiert.
- Nachweis: `test_projection` prüft an allen drei Views Fehler unter 1e-10 px gegen analytische Kontrollpunkte, Bildrand und ROI im 720p-Wasserband.

**Gate 1:** Blender-Integration startet erst, wenn 1.1 bis 1.4 automatisiert bestehen.

## Phase 2: Einzelne Blender-Episode

### 2.1 Prozedurale Szene
- Status: `[x]`
- Aufgabe: Headless Blender baut Meer, Himmel/Licht, Hintergrund, Akteursrigs und konfigurierbare Kameras.
- Abnahme: Szenenbau laeuft nur aus Konfiguration/Seed; Renderer, Version und Parameter werden gespeichert.
- Nachweis: v3: CI [46487651848](https://github.com/liamlangedev/ocean-drowning-sim/actions/runs/46487651848) `coast-720p-demo` und lokal `outputs/look/demo-v3/episode.json`: Blender 4.5.3 LTS / Cycles, `procedural-coast-v3`, Konfiguration, Seed und Samples gespeichert. Zusätzlich GPU-Pfad (OptiX, 2× T4) auf Kaggle mit `cycles_device` im Metadatensatz. Vorher v2: CI 46470923084.

### 2.2 Kamera-Cluster umsetzen
- Status: `[x]`
- Aufgabe: Dreikamera-Startsetup gemass [Kameradokument](docs/camera-triangulation.md): Cluster ca. 2.4 m Basis, ca. 3.2 m Hoehe als Simulationsstart; zwei Ansichten als Stereo-Paar, dritte als zusaetzliche Ansicht.
- Abnahme: Gemeinsame ROI und Zielpixelgroesse im Render verifiziert; Abstaende/FOV sind konfigurierbar; Basis ist als Startannahme und nicht als allgemeines Optimum dokumentiert.
- Nachweis: v3 lokal (`demo-v3`, 16 Frames): max. Projektionsfehler 2.24e-4 px (C-L), 8.9e-5 px (C-M), 2.20e-4 px (C-R); nomineller Kopfdurchmesser im Zentrum 17.49–17.54 px; ROI bei allen drei Kameras im unteren Wasserband. C-M-Overlay Frame 10 und C-R Frame 12 visuell geprüft.

### 2.3 Kurze Episode rendern
- Status: `[x]`
- Aufgabe: Kurze, seed-reproduzierbare Episode mit allen vier Klassen, mehreren Wellenbedingungen und drei Ansichten rendern.
- Abnahme: Frames haben korrekte Zeitindizes; Wiederholung mit gleichem Seed erzeugt identische Szeneparameter; Video ist abspielbar.
- Nachweis: v3 unabhängig zweimal lokal gerendert (`outputs/look/demo-v3` und `demo-v3-repeat`, Seed 11, 16 Frames × 3 Kameras): `labels.jsonl` und `config_sha256` identisch, beide `episode validate --decode` gültig. Die MP4-Bytes unterscheiden sich (Cycles-/Denoiser-Rauschen ist nicht bitgleich). Reproduzierbar sind die Szeneparameter, nicht die Pixel.

### 2.4 Ground-Truth-Labels und Overlay
- Status: `[x]`
- Aufgabe: Pro Frame/Person 3D-Wahrheit, Sichtbarkeit, 2D-Boxen und Klassenlabels schreiben; Debug-Overlay generieren.
- Abnahme: Automatische Validierung besteht; Stichprobenoverlay deckt Labels/Boxen im Video ab; verdeckte Punkte sind als nicht sichtbar markiert statt erfunden.
- Nachweis: v3: `episode validate --decode outputs/look/demo-v3` gültig (16 Frames × 3 Kameras); Sichtbarkeit je Klasse 16/16/16/11 Frames, die absinkende `passive_drowning`-Person bekommt `null` statt einer Box. Gischt ist für die Label-Raycasts ausgeblendet. C-M-Overlay Frame 10 geprüft. Vorher v2: `outputs/ci-720p/coast-720p`.

### 2.5 Sensor-Degradation
- Status: `[x]`
- Aufgabe: Deterministisch degradierte Kopien mit Aufloesung, Kompression, Rauschen, Blur und Glanzlichtvariationen erzeugen.
- Abnahme: Original und degradierte Varianten sind verknuepft; Einstellungen reproduzierbar; Bildgroessen und Labels bleiben synchron.
- Nachweis: `test_sensor`, `test_water_band_and_degraded_coordinate_transform`, 720p-Demo-Manifest mit Hash-Verknüpfungen und allen Stream-Maßen (Original 1280×720, degradiert 640×360).

**Gate 2:** Kein Batch-Datensatz vor bestandenem Einzel-Episoden-Review und validierten Labels.

## Phase 3: Pilot-Datensatz und Datenqualitaet

### 3.1 Schema und Manifest einfrieren
- Status: `[x]`
- Aufgabe: Episode-/Frame-Schema und Dateibenennung dokumentieren und versionieren.
- Abnahme: Validator prueft Pflichtfelder, Koordinaten, Zeitstempel, Sichtbarkeit, IDs und referenzierte Artefakte.
- Nachweis: [Schema v1](docs/data-schema.md); `dataset validate --decode` und CI 46439675729 (Blender-Pilot, 8 Episoden).

### 3.2 Kleines Pilotset generieren
- Status: `[-]`
- Aufgabe: Kleine Anzahl diverser Episoden ueber Seeds und Bedingungen generieren, bevor Umfang hochskaliert wird.
- Abnahme: Alle Clips lesbar; Klassenverteilung und Bedingungen ausgewiesen; visuelle Stichprobe akzeptiert; keine kaputten Annotationen.
- Nachweis: v3-720p-Pilot CI [46487682313](https://github.com/liamlangedev/ocean-drowning-sim/actions/runs/46487682313) `hd-pilot`: 8 Episoden auf 8 Shards gerendert und ohne Blender gemergt, `dataset validate --decode` gültig. Teachable-Machine-Export 96 Train / 96 Val / 192 Test (je 24/24/48 pro Klasse), Kontaktbogen `contact-sheet.jpg`. **Visuelle Freigabe durch den Nutzer offen.**

### 3.3 Episode-basierte Datensplits
- Status: `[x]`
- Aufgabe: Train/Validation/Test anhand getrennter Episoden und Seeds erstellen.
- Abnahme: Automatischer Leakage-Test bestaetigt, dass keine Episode oder benachbarten Frames in mehreren Splits liegen; Holdout-Bedingungen dokumentiert.
- Nachweis: `test_splits_reject_duplicate_seed`, Pilotmanifest 2 Train/2 Val/4 Test; v1-Holdout ab 0.5 m Wellenamplitude ausschließlich im Test.

### 3.4a Frame-Export ohne Videopflicht
- Status: `[x]`
- Abnahme: natives Wasserband mit validierter Kalibrierung und Labels, YOLO direkt auf Frames, Replay separat, Resume ohne erneutes Rendern.
- Nachweis: `outputs/frame-smoke-v1/`: 6 Cycles-PNGs (640×202), 24 mit Vollbild abgeglichene Boxen, YOLO-JSON und Replay-Proxy mit 2 Frames. Vergleich 22,108 s gegen 59,642 s für alten Vollbild-/Videoexport. 36 Unit-/Integrations-Tests (inkl. Frame-Pilot, Sensorvariante, Hash-Prüfung und Teachable-Export) bestanden. Kein Skalierungstest; 3.4 bleibt offen.

### 3.4 Datensatz skalieren
- Status: `[-]`
- Optimierung parallel zum Pilot auf Nutzerwunsch: Wasserband direkt rendern, Frames und Labels als Primärdaten, MP4 nur für Replay, Wiederverwendung fertiger Episoden.
- Aufgabe: Erst nach Pilotfreigabe kontrolliert mehr Szenen generieren; Colab-Sharding und Resume unterstuetzen.
- Abnahme: Unterbrochene Generierung kann fortgesetzt werden; Manifest erkennt Duplikate/Fehler; Speicherkosten und Runtime gemessen.
- Nachweis: Zwei Shards mit Resume im Test; erster Blender-Pilot: 2,463,156 Bytes und 340.4 s aufsummierte Render-/Packzeit. Skalierung über acht Episoden erst nach Freigabe des überarbeiteten Pilots.

**Gate 3:** Fine-Tuning beginnt erst mit validierten Splits und klassengerechtem Pilot-/Trainingsumfang.

## Phase 4: Modell-Baselines und Pflicht-Fine-Tuning

### 4.1 Eingabepipeline
- Status: `[-]`
- Aufgabe: Zeitliche Clips aus Video und Ground Truth laden, Crops mit Wellenkontext erzeugen und Batches bilden.
- Abnahme: Batch-Formen, Labels und Augmentationen getestet; reproduzierbare Datensplits; Fehl-/Randfaelle abgedeckt.
- Nachweis: `test_clips_and_metrics` (16×112×112, Klassen und deterministischer Flip); Crop- und Skalierungs-Randfälle und echter Batch-2-Trainingslauf in CI 46439675729. Neuer 720p-Pilot soll zusätzlich den geänderten Bildpfad im vollständigen Training prüfen.

### 4.2 Einfache Baselines
- Status: `[x]`
- Aufgabe: Mehrheitsklasse und einfacher kinematischer Klassifikator auswerten.
- Abnahme: Macro-F1, per-class Recall und Confusion Matrix gespeichert.
- Nachweis: `baselines.json` im Artefakt `blender-pilot-and-teachable-machine`, CI 46439675729. Kinematik basiert auf Simulator-GT, nicht auf Kamera-Tracking.

### 4.3 Pretrained-Backbone-Baseline
- Status: `[x]`
- Aufgabe: Ausgewaehltes Open-Source-Video-Modell mit eingefrorenem Backbone und trainiertem Projektkopf evaluieren.
- Abnahme: Checkpoint/Lizenz/Hash und Trainingsparameter protokolliert; Evaluation auf Val/Test getrennt.
- Nachweis: CI 46439675729: `model-metrics/frozen/results.json`, zwei Epochen, getrennte Val-/Test-Resultate, synthetischer Test Macro-F1 0.3875 auf dem ersten Pilot.

### 4.4 Pflicht-Fine-Tuning
- Status: `[x]`
- Aufgabe: Mindestens einen vortrainierten Backbone tatsaechlich per LoRA/Adapter oder trainierbaren Backbone-Bloecken auf Projektdaten finetunen.
- Abnahme: Trainingslauf laesst sich wiederaufnehmen; trainierte Parameter sind nachgewiesen; Logs, Konfiguration, Checkpoint-ID/Hash, Split und Kurven sind gespeichert; Held-out-Test ausgewertet.
- Nachweis: CI 46439675729 `model-metrics/finetune/`, Resume von Epoche 1 auf 2; Block 11 nachweislich verändert; Clean-Test Macro-F1 0.4361 auf dem ersten synthetischen Pilot. Kein Ergebnis für die neue 720p-Verteilung.

### 4.5 Ablationen und Fehleranalyse
- Status: `[-]`
- Aufgabe: RGB gegen Kinematik-Fusion, Aufloesung, Wellen-/Lichtbedingungen und Holdout-Szenen vergleichen.
- Abnahme: Resultate nach Bedingungen aufgeschluesselt; False Positives/Negatives anhand gespeicherter Clips untersucht; Grenzen synthetischer Guete erlaeutert.
- Nachweis: CI 46439675729 `model-metrics/ablation/`: RGB/Fusion, clean/degraded, Low-Variation, Seen/Holdout und Fehlerclips. Inhaltliche Fehleranalyse auf neuem Pilot ausstehend.

**Gate 4:** Dashboard zeigt gespeicherte Ergebnisse erst nach stabiler Daten-/Modell-API; UI ist kein Ersatz fuer die Evaluation.

## Phase 5: Debug-Dashboard und Demo

### 5.1 Replay-API
- Status: `[x]`
- Aufgabe: Lokale API fuer Episodenliste, Video, Ground Truth, Modellresultate und Metadaten.
- Abnahme: API kann eine Episode ohne Training laden; Fehler/fehlende Artefakte werden verstaendlich angezeigt.
- Nachweis: `test_replay_http`, MP4 Byte-Range 206 und ungültiger Stream 404; lokaler Aufruf mit und ohne Resultatdatei möglich.

### 5.2 Dashboard
- Status: `[x]`
- Aufgabe: Replay-Ansicht mit Video, Annotationen, Track/Actor-Auswahl und Zeitreihen.
- Abnahme: Labels, Modellscore und Simulator-Wahrheit sind visuell unterscheidbar; UI bezeichnet Scores nicht als echte Notfalldiagnose.
- Nachweis: Lokaler Browser-Check auf `127.0.0.1:8077`: Video abspielbar; Wechsel auf degradierte Ansicht 112 px, vier Akteure, getrennter GT-/Score-Bereich und Hinweis „keine Notfalldiagnose“.

### 5.2a Einheitliches Designsystem für alle Oberflächen
- Status: `[x]`
- Aufgabe (Nutzerwunsch 2026-12-06): Stranddemo, Wache und Replay-Dashboard sollen dieselbe Oberfläche sprechen. Farben, Typografie, Abstände, Radien, Schatten und Bedienelemente kommen aus einer einzigen Quelle.
- Umsetzung: `src/ocean_sim/ui/tokens.css` (Design-Tokens), `src/ocean_sim/ui/base.css` (Reset, Typografie, Layout, Komponenten), `src/ocean_sim/ui/ui.js` (DOM- und Format-Helfer), `src/ocean_sim/ui/fonts/` (Inter, OFL 1.1, aus `assets/fonts/` verschoben). `src/ocean_sim/ui.py` ist die einzige Allow-List für die statischen Dateien der lokalen Server. Die drei Oberflächen-Stylesheets enthalten nur noch Seitenlayout und keine Farbwerte mehr.
- Abnahme: Jede Oberfläche lädt `tokens.css` und `base.css`; keine App-Stylesheet-Datei und kein Inline-Style enthält Farbliterale; Tokens decken alle in `base.css` verwendeten Eigenschaften ab; Unbekanntes unter `/ui/` wird mit 404 beantwortet.
- Nachweis: `tests/test_ui.py` (6 Tests). Browser-Check aller drei Oberflächen auf 1440 px und 390 px: Stranddemo mit fünf Analyseschritten (Boxen, Tabelle, Positionskarte), Wache mit Spurverlust-Hinweis, Sprung zur letzten Sichtung, „Gesehen“ im Protokoll (`actions.json`), Replay mit Simulator-Wahrheit und Zeitreihe. Konsolenfehler: keine.

### 5.2b Pipeline erklärt
- Status: `[x]`
- Aufgabe (Nutzerwunsch 2026-12-06): Eine Seite, die die komplette Pipeline visuell erklärt.
- Umsetzung: `docs/pipeline.html` mit Flussdiagramm (drei Gruppen, elf Stufen), je Stufe einer Karte mit Eingabe, Ausgabe, Artefakt und SVG-Schema, einer Tabelle aller Artefakte, den drei Betriebsarten, den Grenzen und einem Glossar. Alle Grafiken sind Inline-SVG und folgen den Design-Tokens.
- Abnahme: Die Seite wird von allen drei lokalen Servern ausgeliefert; im gebauten Demo-Ordner wird der Pfad auf `ui/` umgeschrieben; im Browser ohne Fehler und ohne horizontales Scrollen auf 390 px.
- Nachweis: `tests/test_ui.py::test_pipeline_page_is_rewritten_for_a_served_site`, HTTP 200 für `/pipeline.html` in `tests/test_review.py` und `tests/test_pipeline.py`; Browser-Check auf 1440 px und 390 px.

### 5.3a Durchgängiger lokaler Vision-Lauf
- Status: `[x]`
- Priorität auf Nutzerwunsch: ein reproduzierbarer Durchlauf von Wasserband-Frames und Labels bis YOLOX, Tracking, Kurzbericht und optionalem Replay. Vorerst keine Optimierung der Trefferquote.
- Nachweis: `python scripts/run_vision.py --output outputs/vision-demo --replay`, 4 Rasterepisoden × 16 Bilder × 3 Kameras; YOLOX- und Track-Daten sowie 12 Replay-Clips geprüft. Wiederholung übernimmt Frames, YOLOX und Replay; Manifest- und MP4-Hash identisch. 36 Tests bestanden.

### 5.3 Reproduzierbare Demo
- Status: `[x]`
- Aufgabe: Demo aus festem Seed/Artefakten ohne erneutes Training bereitstellen.
- Abnahme: README-Anleitung funktioniert aus frischer Umgebung; Demo-Assets und Lizenzhinweise dokumentiert.
- Nachweis: CI 46470923084 erzeugte `coast-720p-demo` aus Seed 11 in frischer Runtime. Lokaler CLI-Vorschau-Demo-/Replay-Pfad getestet; keine externen Assets oder Modellgewichte nötig.

---

# Produktpfad: Assistenz für Rettungsschwimmer an festen Strandkameras

Auf Nutzerwunsch vom 2026-11-30 priorisiert (siehe [Produktplan](docs/product-plan.md) und `docs/decisions.md`, „Umfangsänderung Produktpfad“). Phasen 0–5 bleiben gültig. Offene Punkte dort (0.1/0.3 Colab, 3.2 visuelle Freigabe, 3.4, 4.5) laufen parallel weiter und blockieren den Produktpfad nicht. Jede Metrik nennt ihre Datenquelle: `sim`, `real-drohne`, `real-strand` oder `gestellt`.

## Phase 6: Echte Daten

### 6.1 Datenregister und Lizenzen
- Status: `[x]`
- Aufgabe: Jede reale Quelle mit URL, Version/DOI, Lizenz, Prüfdatum, Perspektive, Umfang und Zweck erfassen; Ablage unter `outputs/real/<quelle>/`, nie in Git.
- Abnahme: Register in `docs/data-register.md`; für jede verwendete Quelle ist die Lizenz am Original geprüft; nicht geprüfte Quellen sind als „nicht verwenden“ markiert.
- Nachweis: [`docs/data-register.md`](docs/data-register.md). MOBDrone-Lizenz am Original geprüft (Zenodo-API `cc-by-4.0`, 2026-11-30), MD5 beider Dateien = Zenodo. SeaDronesSee und Gwangalli als „nicht verwenden, bis geprüft“ markiert, RipVIS nur Kontext.

### 6.2 MOBDrone-Ingest und Video-Splits
- Status: `[x]`
- Aufgabe: MOBDrone-Videos (5,5 GB) und Personen-Annotationen laden, Prüfsummen festhalten, COCO in ein internes Format (Frame, Box, `track_id`, Video) überführen, Frames bei Bedarf aus den Videos dekodieren statt 243 GB Bilder zu laden.
- Abnahme: Validator prüft Box-Grenzen, Frame-Zuordnung und `track_id`-Kontinuität; Split nach ganzen Videos mit automatischem Leakage-Test; Boxgrößen-Verteilung je Split ausgewiesen; Overlay-Stichprobe visuell geprüft.
- Nachweis: `python -m ocean_sim.real ingest/validate --media/sheet` auf `outputs/real/mobdrone/`: 66 Videos, 126.170 Frames, 113.408 Boxen, `validate --media` gültig (Frames und Größe jedes Videos neu geprobt, Boxgrenzen, eindeutige `track_id` je Frame, Label-Hashes). Split nach 49 Flügen (Seed 164, bester `split_score` aus 0–255, nur Label-Statistik): Train/Val/Test = 43/11/12 Videos, 71/13/16 % der Frames, beide Tage in jedem Split. Boxgrößen je Split im Register. `tests/test_real.py` (4 Tests: Ingest, Leakage-Ablehnung, kaputte Box und Hash, Frame-Zugriff mit Farbprüfung und frühem Abbruch). Kontaktbogen und Box-Vergrößerung visuell geprüft. Befunde: Dateiname-Alias, 4 nicht annotierte Endframes, Personen auch auf Booten und am Strand gelabelt.

### 6.3 Weitere Quellen prüfen
- Status: `[ ]`
- Aufgabe: SeaDronesSee (Lizenz am Original), Gwangalli beach (Perspektive, Umfang), weitere Strandkamera-Quellen recherchieren.
- Abnahme: Für jede Quelle Entscheidung „verwenden / nur Kontext / nicht verwenden“ mit Begründung im Register.
- Nachweis:

### 6.4 Protokoll für eigene Strandaufnahmen
- Status: `[ ]`
- Aufgabe: Aufnahmeprotokoll nach Produktplan §4: Genehmigungen, Einwilligung, Sicherheit, Hardware, Synchronisation, Kalibrierung, Szenenliste, Labeling, Datenschutz.
- Abnahme: `docs/field-recording-protocol.md` mit Checkliste und Einwilligungsvorlage; vom Nutzer durchgesehen.
- Nachweis:

**Gate 6:** Detektor-Fine-Tuning (7.3) nur auf Quellen mit geprüfter Lizenz und eingefrorenem realem Testsplit.

## Phase 7: Personendetektor auf echten Daten

### 7.1 Zero-Shot-Baseline
- Status: `[-]`
- Demo-Erweiterung auf Nutzerwunsch: YOLOX-Personenerkennung auf den Turmkameras und zusätzliche Simulationsbesetzungen mit Bewegungsvarianten.
- Aufgabe: RT-DETRv2-r18 (Apache-2.0, COCO) mit Klasse „person“ auf dem MOBDrone-Testsplit auswerten; Revision und Hash pinnen.
- Abnahme: AP50, Recall bei fester Präzision und Recall nach Boxgröße (<16, 16–32, 32–64, >64 px) gespeichert; Laufzeit pro Frame (CPU/T4) gemessen; Stichprobe der Fehler gespeichert. Quelle `real-drohne`.
- Nachweis:

### 7.2 Kachelung für kleine Objekte
- Status: `[ ]`
- Aufgabe: Überlappende Kacheln plus Zusammenführung (NMS) über Kachelgrenzen.
- Abnahme: Unit-Tests für Koordinatenrückrechnung und Doppelte an Kachelgrenzen; Recall-Gewinn bei <32 px gegen 7.1 gemessen, Laufzeitkosten ausgewiesen.
- Nachweis:

### 7.3 Fine-Tuning auf echten Daten
- Status: `[-]`
- Aufgabe: Detektor auf MOBDrone-Train (plus geprüfte Zusatzquellen) feinabstimmen, Kaggle-T4, mit Resume; Ablation echt / echt+Sim / nur Sim.
- Abnahme: Konfiguration, Checkpoint-Hash, Kurven und Ergebnisse auf dem eingefrorenen realen Test gespeichert; Vergleich gegen 7.1; Gewichte nicht in Git.
- Zwischenstand: Kachel-AP50 Val/Test: Zero-Shot 0,2753/0,1252, 8 Epochen 0,2587/0,2682, 16 Epochen 0,0030/0,0012 (Score-Floor 0,05). Berichte unter `outputs/kaggle-detector-{prev,16ep}/eval/`. Kaggle-Kontrolllauf [`ocean-sim-detector-lr-probe`](https://www.kaggle.com/code/hennoknut/ocean-sim-detector-lr-probe) beendet mit `CANCEL_ACKNOWLEDGED` (Snapshot `7f9f8e6`). Versuchsplan: gleiche kleine Trainingsstichprobe, zwei Lernraten, Zero-Shot und pro Epoche dieselbe Val-Stichprobe, kein Test. Kein neues Volltraining vor der Auswertung.

### 7.4 Fehleranalyse
- Status: `[ ]`
- Aufgabe: Falsch-Positive (Wellenkämme, Bojen, Boote, Vögel, Gegenlicht) und Falsch-Negative (Distanz, Teilverdeckung) kategorisieren.
- Abnahme: Kategorien mit Häufigkeiten und Beispielausschnitten; abgeleitete Maßnahmen in den Entscheidungen.
- Nachweis:

## Phase 8: Tracking und Karte

### 8.1 Mehrpersonen-Tracker
- Status: `[-]`
- Aufgabe: IoU-plus-Kalman-Tracker im ByteTrack-Stil mit explizitem Zustand „verloren“ (Zeitpunkt, letzte Position).
- Abnahme: Unit-Tests (Kreuzung, Verdeckung, Wiederfinden); IDF1, MOTA und ID-Wechsel pro Minute gegen MOBDrone-`track_id` auf dem Testsplit.
- Nachweis:

### 8.2 Triangulation aus Detektorboxen
- Status: `[ ]`
- Aufgabe: `triangulate.locate` mit Detektor-/Tracker-Boxen statt Sim-Boxen speisen; Zuordnung derselben Person über Kameras (Epipolar-Abstand).
- Abnahme: Positionsfehler Median/p90 auf Sim-Episoden mit Detektorboxen gegen die bisherigen Sim-Box-Werte (0,12–0,18 m); Fehlzuordnungen gezählt. Quelle `sim`.
- Nachweis:

### 8.3 Kalibrierung echter Kameras
- Status: `[ ]`
- Aufgabe: Intrinsik per Schachbrett, Extrinsik über Passpunkte; Ausgabe im Kameraformat der Simulation; Einzelkamera-Fallback über Wasserebenen-Homografie.
- Abnahme: Werkzeug mit Test auf synthetischen Passpunkten; Reprojektionsfehler ausgewiesen; Dokumentation in `docs/camera-triangulation.md`.
- Nachweis:

## Phase 9: Hinweissignal

### 9.1 Regelbasierte, erklärbare Hinweise
- Status: `[-]`
- Nutzerpriorität: zuerst eine vollständige lokale MP4-Kette mit erklärbarem Spurverlust-Hinweis, ohne Simulatorlabels oder Mehrkamera-Fusion. Einheitstests für Schwellwert, Wiedererfassung und Zonengrenze bestanden. Stillstand, Abdrift und Feldmetriken offen.
- Aufgabe: Regeln pro Track: im Wasser verloren > T s, Stillstand bei großer Distanz, Abdrift aus der Badezone; jeder Hinweis trägt Grund und Dauer.
- Abnahme: Unit-Tests je Regel; Auswertung auf Sim (Vorwarnzeit, Recall `passive_drowning`) und auf realem Drohnenmaterial ohne Notlagen (Fehlhinweise pro Stunde).
- Nachweis:

### 9.2 Gelerntes Zeitmodell pro Track
- Status: `[ ]`
- Aufgabe: Track-Crops → DINOv2-Merkmale (`auto_teachable.fit`) bzw. ViViT (`train.py`) → kalibrierte Wahrscheinlichkeit; nur als Ergänzung zu 9.1.
- Abnahme: Kalibrierung (ECE) und Nutzen gegenüber 9.1 auf Sim-Holdout und gestellten Szenen; ehrlich gekennzeichnet als `sim`/`gestellt`.
- Nachweis:

## Phase 10: Rettungsschwimmer-Konsole

### 10.1 Replay- und Live-Konsole
- Status: `[-]`
- Lokale MP4-Teilkette verifiziert: 64 Bilder einer Turmkamera ohne Simulationslabels verarbeitet; zwei YOLOX-Spurverlust-Hinweise bei 1 s Vorführschwelle. Browser: Hinweis springt zu 3,5 s, Thumbnail sichtbar, „Gesehen“ im lokalen Log. Kaputte MP4 zeigt Fehler ohne Hinweise. `outputs/watch-replay/review.json`, `tests/test_review.py`. Live und Real-Replay bleiben offen.
- Teilergebnis für den verkleinerten Umfang ist die Replay-Demo mit neun Simulationen, drei festen Kameras und Trainingsbildern. Die Bildanalyse zeigt je Frame die Klassen und Sichtbarkeit aus der Simulation, die Position aus zwei oder drei Ansichten und verfügbare Modellvorhersagen. 27 Kameraclips mit 1280×402 px und 2.350 Boxen im Wasserband geprüft.
- Aufgabe: Lokale Web-Konsole auf Basis von `dashboard.py`: Kamerabilder mit Boxen/IDs, Karte mit Badezone und Distanzringen, Personenliste nach Hinweisstufe, Buttons Quittieren / Einsatz / Fehlhinweis mit Log; sichtbare Ausfallmeldung.
- Abnahme: HTTP-Tests für API und Log; Browser-Check mit Sim- und Real-Replay; Kennzeichnung „Assistenz, keine Diagnose“.
- Nachweis: Teilnachweis 2026-12-06: Die Konsole nutzt jetzt das gemeinsame Designsystem (5.2a) und liefert `/pipeline.html` aus. Browser-Check mit synthetischem MP4 und Stub-Detektor: Hinweis springt zur letzten Sichtung, Boxen für aktive Spur und letzte Sichtung sichtbar, „Gesehen“ erzeugt einen Eintrag in `actions.json`, Zähler wechselt auf „0 offen“. Real-Replay und Live-Eingang bleiben offen.

### 10.2 Live-Eingang und Laufzeit
- Status: `[ ]`
- Aufgabe: RTSP-/Webcam-Eingang, Frame-Zeitstempel, Pipeline in Echtzeit mit Frame-Dropping statt Stau.
- Abnahme: fps und Ende-zu-Ende-Latenz auf Laptop (CPU/GPU) gemessen und dokumentiert; Test mit aufgezeichnetem Stream.
- Nachweis:

## Phase 11: Lernschleife

### 11.1 Feedback zu Labeling
- Status: `[ ]`
- Aufgabe: Konsolen-Log und unsichere Detektionen → Auswahl (Hard Negatives) → CVAT-kompatibler COCO-Export → Re-Import.
- Abnahme: Rundlauf-Test Export/Import ohne Verlust; Auswahlregel dokumentiert.
- Nachweis:

### 11.2 Nachtraining mit Regressionstest
- Status: `[ ]`
- Aufgabe: Nachtraining (Kaggle) mit versionierten Modellen (Hash, Datenstand, Metriken); Freigabe nur, wenn der eingefrorene reale Test nicht schlechter wird.
- Abnahme: Ein vollständiger Durchlauf mit Modell-Register und Vergleichsbericht.
- Nachweis:

## Phase 12: Drohnen-Schnittstelle (nur Simulation)

### 12.1 Einsatzziel-Export
- Status: `[ ]`
- Aufgabe: Weltposition plus Unsicherheit als GeoJSON und MAVLink-Mission-Item, nur nach Freigabe in der Konsole.
- Abnahme: Schema-Tests; Test im PX4/ArduPilot-SITL; keine realen Flüge.
- Nachweis:

## Phase 13: Realistischere Simulation

### 13.1 Realistische Menschen
- Status: `[!]`
- Aufgabe: MPFB/MakeHuman-Menschen (CC0-Output) mit Variation in Körper, Haut, Badekleidung; an vorhandene Bewegungslogik riggen.
- Abnahme: Lizenz dokumentiert; Labels/Raycasts weiter gültig (`episode validate --decode`); visuelle Freigabe durch den Nutzer.
- Nachweis: Blocker: Installation des Add-ons wurde vom Berechtigungssystem abgelehnt; der Nutzer führt sie selbst aus (Befehl und SHA-256 in `docs/decisions.md`).

### 13.2 Einsatznahe Kamera und Störer
- Status: `[ ]`
- Aufgabe: Turmhöhe 3–8 m, Bojen/Boote/Vögel als Störer, Ostsee-Licht.
- Abnahme: Konfigurierbar, getestet, Kontaktbogen geprüft.
- Nachweis:

### 13.3 Domain-Gap messen
- Status: `[ ]`
- Aufgabe: Nutzen von Sim-Daten für Detektor und Hinweissignal auf echtem Test messen.
- Abnahme: Ablation echt / echt+Sim / nur Sim mit Ergebnis in `decisions.md`.
- Nachweis:

## Phase 14: Feldtest-Vorbereitung

### 14.1 Genehmigungen und Partner
- Status: `[ ]`
- Aufgabe: Strandbetreiber/Gemeinde, DLRG/Wasserwacht, Datenschutz.
- Abnahme: Schriftliche Zusagen bzw. dokumentierte Absagen; durch den Nutzer.
- Nachweis:

### 14.2 Aufnahmetag
- Status: `[ ]`
- Aufgabe: Aufnahme nach Protokoll 6.4, gestellte Szenen mit Rettungsschwimmern, Verpixelung am Gerät.
- Abnahme: Daten vollständig, kalibriert, gelabelt; Einwilligungen vorhanden.
- Nachweis:

### 14.3 Erste reale Strandauswertung
- Status: `[ ]`
- Aufgabe: Detektion, Tracking, Karte und Hinweise auf `real-strand`/`gestellt` auswerten.
- Abnahme: Bericht mit allen Metriken aus Produktplan §5, getrennt nach Quelle; Grenzen benannt.
- Nachweis:

**Gate Produkt:** Keine Aussage zu realer Erkennungsleistung am Strand vor 14.3.

## Aenderungsprotokoll

| Datum | Aenderung | Nachweis/Commit |
|---|---|---|
| 2026-11-30 | Fahrplan initial erstellt; alle Implementierungsschritte noch offen. | Dokumentationscommit folgt. |
| 2026-11-30 | Phase-0-Zwischenstand: 0.2 lokal verifiziert; 0.1/0.3/0.4 vorbereitet. Vor Phase 1 für angekündigten manuellen Teachable-Machine-Schritt pausiert. | `notebooks/colab_pipeline.ipynb`, `uv sync --locked`, 4 lokale Tests; siehe Einzel-Nachweise. |
| 2026-11-30 | Pipeline zuerst lokal statt Colab; Blender-Pilot, ViViT-Fine-Tuning/Resume und Teachable-Machine-Export; Teachable Machine bleibt manuelle Zusatzbaseline. | `0a7566d`, CI 46439675729. |
| 2026-11-30 | Auf Wunsch 720p-Küstenkomposition und Wasserband eingeführt. Erstes echtes Cycles-Vollbild und GT-Overlay geprüft, alle drei Streams dekodiert; früheres Fine-Tuning gilt nur für den ersten Pilot. | `2c01476`, CI 46470923084 / `coast-720p-demo`. |
| 2026-11-30 | Optik v3 nach Nutzerfeedback; Schwimm-/Passiv-Tiefe in der Physik geändert; CI rendert den 720p-Pilot geshardet auf 8 Runnern; Kontaktbogen-Werkzeug. Frühere Modellwerte gelten nicht für v3. | `docs/decisions.md` (Optik v3), Commit folgt. |
| 2026-11-30 | Auf Wunsch: Teachable Machine vorläufig automatisiert (`ocean_sim.auto_teachable`, DINOv2-small eingefroren plus TM-Kopf); manueller Lauf folgt durch den Nutzer. Erster Lauf auf v3-Pilot: Macro-F1 Val 0.756 / Test 0.693 (Einzelbilder, synthetisch). Kaggle-GPU-Launcher (2× T4, OptiX ≈10.5 s/Frame). | CI 46487682313 `hd-pilot`, `outputs/hd/auto-teachable/results.json` |
| 2026-11-30 | Auf Wunsch: Mehrkamera-Triangulation mit Fehlermessung und Rettungsschwimmer-Karte; englisches Pitch-Deck im Strand-Thema mit Nahaufnahmen. Triangulation ist eine Zusatzfunktion außerhalb der Phasen 0–5. | `test_triangulation_and_map`, `outputs/hd/triangulation/summary.json` (Median 0,12–0,18 m), `docs/decisions.md` |
| 2026-11-30 | Umfangsänderung auf Nutzerwunsch: Produktpfad (Phasen 6–14) für feste Strandkameras auf echten Daten, Lernschleife, Drohnen-Schnittstelle nur in SITL. Phasen 0–5 bleiben bestehen. MOBDrone-Annotationen geladen (126.170 Frames, 113.408 Personenboxen, 66 Clips). | `docs/product-plan.md`, `docs/decisions.md` |
| 2026-11-30 | Auf Wunsch wird direkt auf `main` gearbeitet: `main` per Fast-Forward auf `implementation/roadmap` (`3bdab7f`) gebracht, kein Force-Push; CI läuft jetzt auch bei Pushes auf `main`. | `.github/workflows/pipeline.yml` |
| 2026-11-30 | Auf Wunsch des Nutzers: Branch `implementation/roadmap` gelöscht (vollständig in `main`), alle Commits auf Autor Liam Lange umgeschrieben ohne Co-Author-Zeilen (Force-Push auf `main`, Inhalt unverändert), Repository öffentlich. Commit-Hashes in diesem Dokument auf die neuen Hashes umgestellt; CI-Run-IDs bleiben gültig. Vorher die History auf Tokens, Kontonamen und lokale Pfade geprüft (keine Funde). | `git diff backup/pre-rewrite main` leer |
| 2026-11-30 | 6.1 und 6.2: Datenregister; MOBDrone geladen (MD5 geprüft), `ocean_sim.real` (Ingest für Videos plus COCO, Split nach Flügen, Validator, Frame-Decoder, Kontaktbogen). | `docs/data-register.md`, `tests/test_real.py` |

| 2026-12-01 | 7.3: Vorhandene Testmessung der 8 Epochen nachgetragen und nach dem 16-Epochen-Einbruch einen begrenzten Kaggle-Lernratenvergleich für Train/Val gestartet. | Snapshot `7f9f8e6`, Kaggle-Version 1; 7 Detektor- und 4 Tracker-Tests lokal bestanden. |

| 2026-12-01 | Auf Nutzerwunsch Demo auf Simulationen aus drei festen Kameras und das Teachable-Machine-Bildprojekt begrenzt. | `scripts/build_station.py`, 27 abspielbare Perspektiven und 96 Trainingsbilder. |

| 2026-12-01 | Acht zusätzliche Besetzungen mit ein bis acht Personen. YOLOX-S auf allen 51 Kameraclips ausgewertet. | 160 Treffer auf 2.350 Blender-Referenzboxen und 64 auf 2.427 Raster-Referenzboxen bei IoU ≥ 0,5 und Score ≥ 0,10. `outputs/station/catalog.json`, Kaggle `seewacht-yolox-variants` v1. |

| 2026-12-01 | Wasserband direkt gerendert und Modelle von MP4-Verarbeitung entkoppelt. | `outputs/frame-smoke-v1/`, `test_water_frame_pipeline`, `test_crop_preserves_ray_geometry`. |

| 2026-12-01 | Vision-Pipeline als Ein-Befehl-Lauf mit Kurzbericht und optionalem Replay. | `outputs/vision-demo/vision-report.json`, `outputs/vision-demo-resume.log`, 36 Tests. |

| 2026-12-02 | Lokale MP4-Wache mit YOLOX, Spurverlust-Hinweisen, Zeitsprung und Entscheidungsprotokoll. | `scripts/watch_video.py`, `outputs/watch-replay/`, 41 Tests einschließlich kaputter Quelle und HTTP-Log. |

| 2026-12-06 | Auf Nutzerwunsch: gemeinsames Designsystem für Stranddemo, Wache und Replay-Dashboard; Pipeline-Erklärseite mit Flussdiagramm und elf Stufen. | 5.2a, 5.2b; `src/ocean_sim/ui/`, `src/ocean_sim/ui.py`, `docs/pipeline.html`, `tests/test_ui.py`, Branch `ui/rework`. |

| 2026-12-07 | Auf Nutzerwunsch lokale Zuverlässigkeit statt weiterer Features: ungültige Konfigurationswurzeln verständlich zurückgewiesen, konkurrierende JSON-Speicherung und Fehlerbereinigung abgesichert; vorhandene Erkennungsdemo erhalten. | `tests/test_config.py` (6 Regressionstests), gesamte Suite 55 Tests bestanden; 100 konkurrierende Speichervorgänge ohne Restdateien. |
| 2026-12-07 | M1 Coastal: vorhandenes Rig wiederverwendet, Kraulbewegung und Kontakt-Gischt korrigiert, zweite kleine Vorschau gerendert. CI-Testumgebung um fehlendes SciPy und das Inferenzextra ergänzt. | `outputs/quality-v4/coastal-review/`, 133 Tests der isolierten Staging-Fassung inkl. Blender/MPFB; keine optische Abnahme. |
| 2026-12-07 | M1-Abnahmekandidat: gepackte MPFB-Hautmasken, geriggtes Teilmesh für Schwimmbekleidung und nativer Nahvergleich. | `outputs/quality-v4/m1-native-closeups/`, 134 Tests im isolierten Stand; erster Dreikamera-Versuch per Zeitlimit sauber abgebrochen. |
| 2026-12-07 | Kalibrierte V4-Dreikamera-Probe fertig; Teilfreigabe der Figurenoptik. Kaggle-Qualitätsprobe offline vorbereitet und Pflichtprüfung für private Asset-Datasets ergänzt. | `outputs/quality-v4/m1-water-review/review/`, 146 Tests im isolierten Code-Stand einschließlich Argumentübergabe im lokalen Python-Subprozess; Kaggle-Metadaten lesend verifiziert; kein GPU-Auftrag. |

## Regeln zum Abhaken

- Checkbox nur auf `[x]` setzen, wenn das Abnahmekriterium tatsaechlich erfuellt ist.
- In der Zeile `Nachweis` konkrete Tests, Artefaktpfade, Messwerte oder Commit-Hash eintragen.
- Bei teilweiser Arbeit `[ ]` belassen und `In Arbeit` als Projektstatus/Notiz fuehren; bei externem Hindernis `[!]` samt Blocker setzen.
- Abhaengigkeiten/Gates nicht ueberspringen. Eine begruendete Umplanung muss hier und in `docs/decisions.md` festgehalten werden.
- Bei jeder Implementierungssession Aenderungsprotokoll, Status, Abnahme und offene Blocker aktualisieren.
