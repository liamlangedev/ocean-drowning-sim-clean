# Technischer Masterplan: Ocean Drowning Simulation

## 1. Ziel und Grenzen

Erstellen einer reproduzierbaren synthetischen 3D-Umgebung fuer kurze Meeresszenen, Ground-Truth-Annotationen und ein zeitliches Modell, das vier simulierte Bewegungs-/Sichtbarkeitsklassen unterscheidet. Das Ziel ist ein technischer Projektprototyp und eine kontrollierte Ablationsstudie, nicht ein reales Rettungssystem.

Kernhypothese: Zeitliche visuelle Merkmale und relative Bewegung zur lokalen Wellenoberflaeche koennen in den synthetischen Szenen nuetzlicher sein als ein einzelner Frame oder reine Kopfbewegung im Bild. Die Simulation soll auch Gegenbeispiele enthalten, damit Wellenbewegung nicht mit menschlicher Eigenbewegung gleichgesetzt wird.

## 2. Festgelegte Rahmenbedingungen

- Umgebung: ausschliesslich Meer als primaerer Szenenfokus; Strand-/Kuestenkameras beobachten die Wasserflaeche.
- Compute: Google Colab. Zur Laufzeit verfuegbare GPU, VRAM, Blender-Binary und Laufzeitlimit zuerst erfassen. Keine Annahme, dass dauerhaft eine bestimmte GPU oder GPU-Render-Unterstuetzung vorhanden ist.
- Engine: Blender, headless und per Python/CLI steuerbar. Agenten koennen Skripte, Seeds, Renderjobs und Validierungen ohne manuelle GUI-Schritte ausfuehren.
- Daten: synthetische Trainings- und Testszenen. Echte Videos sind optionaler qualitativer Kontext; keine Abhaengigkeit von Real-World-Videos.
- Fine-Tuning: mindestens ein Open-Source-vortrainiertes Modell wird auf projektspezifischen synthetischen Szenen finetuned. Pretrained-Modell, Gewichte und Code muessen vor Nutzung auf Lizenz, Zugriff, Modellkarte und Colab-Kompatibilitaet geprueft werden.
- UI: Debug-Dashboard nach dem Kernpfad; keine Echtzeit-Rettungsalarme.

## 3. Empfohlene Systemarchitektur

### Ebene A: Szenario- und Parameterdefinition

YAML/JSON-Konfigurationen definieren Seed, Wellenregime, Wind-/Driftrichtung, Licht, Kameras, Akteure, Bewegungszustand, Dauer, Renderauflosung und Sensor-Degradation. Jede Szene muss deterministisch aus Seed plus Konfiguration reproduzierbar sein. Parameterbereiche werden zentral gespeichert, nicht in mehreren Skripten dupliziert.

### Ebene B: Physik und Akteursbewegung

Implementiere einen kleinen, testbaren Python-Kern, getrennt von Blender:

- Mehrkomponenten-Wellenfeld mit Richtung, Amplitude, Wellenlaenge, Phase und zeitlicher Entwicklung. Ein Gerstner-artiges Feld ist als kontrollierbare Approximation geeignet; es ist keine vollstaendige Ozeanfluid-Simulation.
- Funktionen fuer Oberflaechenposition/-hoehe und lokale Normale; dazu eine Driftkomponente. Ground Truth speichert die lokale Oberflaeche am Akteur, damit Bewegungen relativ zur Welle analysiert werden koennen.
- Zustandsmaschinen fuer `swimming`, `treading_safe`, `active_drowning` und `passive_drowning`. Parameter wie Fortbewegung, Rumpflage, Armaktivitaet, zeitliche Ermuedung, Sichtbarkeit und Drift werden randomisiert. Vermeide starre Behauptungen ueber universelle Frequenzen oder Verhaltensdauern; Bereiche dienen ausschliesslich als Simulationsparameter.
- Wellenheave wirkt auf alle Akteure. Die Unterscheidung darf daher nicht bloss auf vertikalem Bildfluss beruhen.
- Physik-PoC laeuft ohne Blender, erzeugt Kurven und besteht Unit-Tests fuer Endlichkeit, Bounds, Seed-Reproduzierbarkeit und Klassenunterschiede.

### Ebene C: Blender-Szene und Rendering

- `blender -b ...` als reproduzierbarer Entry Point; Blender-Version wird festgehalten.
- Prozedurales Meer-Mesh/Shader, Himmel, Sonne, Kuesten-/Hintergrundelemente, Personen-Rigs und Kameras. Wasseroptik ist fuer die Zielauflosung brauchbar, nicht als wissenschaftliche Lichtbrechungssimulation auszugeben.
- Headless Rendern mit EEVEE fuer schnelle Iteration als Startpunkt. Cycles nur nach Colab-Kompatibilitaets- und Laufzeitmessung; bei fehlender GPU-Unterstuetzung auf CPU/EEVEE ausweichen.
- Sensorvariationen nach dem Rendern: Aufloesung, Kompression, Bewegungsunschaerfe, Rauschen, Kontrast, Glanzlicht/Clipping und teilweise Verdeckung. Varianten werden protokolliert und nicht zufaellig ausserhalb des Seeds gezogen.
- Ein kurzer visueller PoC wird vor Dataset-Grossproduktion abgenommen. Kein Renderbudget fuer hunderte Episoden, bevor Labels und Bildausschnitt plausibel sind.

### Ebene D: Annotationen und Dataset

Pro Episode speichern:

- `episode_id`, Seed, Konfiguration, Simulator-/Asset-Version, FPS, Aufloesung und Kamera-Kalibrierung.
- Pro Frame/Akteur: Actor-ID, Klassenlabel, 3D-Position und -Orientierung, lokale Wasserhoehe/Normale, Bewegung relativ zur Stroemung, Submersion-/Sichtbarkeitszustand, 2D-Bounding-Box, optionale Keypoints und Projektions-/Occlusion-Status.
- Keine Ground-Truth-Behauptung fuer Pixel, die durch Wasser/Okklusion nicht beobachtbar sind. Sichtbarkeit explizit annotieren.
- Speicherung zunaechst als JSONL/NPZ bzw. Parquet, sofern Colab-Abhaengigkeiten und Schema stabil sind. Videos als MP4; Manifest verknuepft Video, Labels und Konfiguration.
- Aufteilung nach Szenen-Seed und Bedingungen, nicht nach benachbarten Frames: Train/validation/test duerfen keine nahezu identischen Frames derselben Episode teilen.

### Ebene E: ML und obligatorisches Fine-Tuning

Empfohlener erster Modellpfad: Clip-Klassifikation eines getrackten/aus Ground Truth zugeschnittenen Akteurs plus Umgebung. Modell mit Video-Backbone und kleinem projektspezifischem Kopf; Backbones anfangs einfrieren und LoRA oder letzte Transformer-Bloecke trainieren, wenn Speicher reicht.

- Eingabe: zeitlicher Clip, zunaechst kompakte Konfiguration (z.B. 16 Frames, 112 oder 160 Pixel Crop). Umgebung um den Akteur beibehalten, damit Wellenkontext sichtbar bleibt.
- Ausgang: vier Klassen sowie optional ein kalibrierter, nur als Modellscore bezeichneter Risikowert. `passive_drowning` ist eine synthetische Szenenklasse, nicht eine Diagnose.
- Kandidaten erst nach Colab-Probe festlegen: Hugging Face `transformers`-kompatibler Video-Backbone (z.B. VideoMAE-Variante mit verfuegbaren Gewichten) plus `peft`-LoRA oder selektives Fine-Tuning. Checkpoint-Lizenz und Modellverfuegbarkeit pruefen; Modellnamen aus frueheren Notizen sind Vorschlaege, keine bestaetigten Abhaengigkeiten.
- Fine-Tuning ist erst nachweislich erfolgt, wenn Checkpoint-ID/Hash, Trainingskonfiguration, Train-/Val-Split, Epochen/Schritte, Losskurve und Evaluation gespeichert sind. Linear Probe auf eingefrorenen Features allein nur dann als Fine-Tuning deklarieren, wenn der trainierte Kopf selbst Teil des Modells ist und die Projektdefinition das akzeptiert; vorzugsweise Backbone-Adapter oder -Bloecke tatsaechlich mittrainieren.
- Baselines: Klassenprior/Mehrheitsklasse, einfacher kinematischer Feature-Klassifikator und eingefrorener Backbone mit trainiertem Kopf. Vergleich gegen das finetunete Modell.
- Metriken: Macro-F1, per-class Precision/Recall, Confusion Matrix, Balanced Accuracy und False-Positive-Rate pro Szenenbedingung. Clip-/Episode-aggregierte Ergebnisse; keine Frame-Leakage.
- Split/Stratifizierung nach Wellenstaerke, Kamerawinkel, Entfernung, Glare, Verdeckung und Zielpixelgroesse. Synthetic-test misst nur Generalisierung innerhalb der definierten Simulationsdomäne.

### Ebene F: Evaluation und Ablation

Mindestens diese Ablationen:

1. Nur RGB-Clip vs. RGB plus einfache Tracks/kinematische Features.
2. Wellen-/Lichtvariationen aus vs. ein.
3. Hohe vs. degradierte Zielauflosung.
4. Seen-condition Test vs. zurueckgehaltene Parameterbereiche/Seeds.
5. Eingefrorene Backbone-Baseline vs. tatsaechliches Fine-Tuning.

Ergebnisplots mit Bedingungen und Unsicherheiten. Ein gutes synthetisches Ergebnis belegt nicht die Erkennung realer Ertrinkungsfaelle.

### Ebene G: Debug-Dashboard

Schlankes Replay-UI als spaeter Arbeitsschritt. Python FastAPI kann Episode-Metadaten, Video und Annotationen ausliefern; HTML/JS/Vite ist ausreichend. Ansichten: Videoplayer mit Ground-Truth-Overlay, Akteur-ID/Klasse, 2D-Bounding-Box, Zeitverlauf von Sichtbarkeit und Bewegungsfeatures, Modellvorhersage/Confusion. Eine optionale Draufsicht visualisiert Ground-Truth-Positionen. UI ist Diagnosewerkzeug, kein Operator-Alarm.

## 4. Colab-Workflow

Notebook/CLI soll in klaren, wiederaufnehmbaren Schritten laufen:

1. Runtime-Preflight: Python, GPU/VRAM, Speicherplatz, Blender-Version/-Binary, installierbare Pakete.
2. Installiere gepinnte Python-Abhaengigkeiten und hole Blender nur aus offizieller Distribution. Ausgabe und Versionsmanifest sichern.
3. Unit-Tests fuer Physik/Schema ausfuehren.
4. Eine Seed-Szene rendern und Video, Labels und Overlay validieren.
5. Kleine Smoke-Dataset-Generierung.
6. Split-Manifeste erzeugen und auf Actor-/Episode-Leakage pruefen.
7. Fine-Tuning mit Checkpoints/Resume und Trainingslogs.
8. Evaluation/Ablationen und Plots.
9. Artefakte in Colab-Dateisystem speichern und optional auf Google Drive kopieren. Drive-Schreibvorgaenge und Session-Timeouts beruecksichtigen.

GPU-Rendern ist nicht vorausgesetzt: Blender und ML koennen unterschiedliche Runtime-Anforderungen haben. Erst ein kleiner Benchmark entscheidet, ob Rendering auf derselben Colab-Instanz sinnvoll ist.

## 5. Repo-Vorschlag

```text
ocean-drowning-sim/
  README.md
  PLAN.md
  configs/
    scene_defaults.yaml
    train_video.yaml
  docs/
    camera-triangulation.md
    decisions.md
    data-schema.md
  src/
    physics/ocean.py
    physics/actor_state.py
    blender/build_scene.py
    blender/render_episode.py
    data/validate_episode.py
    data/build_manifest.py
    models/dataset.py
    models/video_classifier.py
    models/train.py
    models/evaluate.py
    dashboard/app.py
  tests/
    test_ocean.py
    test_actor_state.py
    test_projection.py
  notebooks/
    colab_pipeline.ipynb
  outputs/                 # ignored/generated
```

## 6. Milestones / Definition of Done

### M0: Colab feasibility

Preflight script verifies versions; a trivial Blender scene renders one frame; a small video-model forward/backward pass fits the available accelerator. Checkpoints and artifacts can be persisted. Ergebnis: gemessene statt angenommene Aufloesung/Batches/Runtime.

### M1: Simulations-PoC

Ein Skript rendert eine kurze Szene mit allen vier Bewegungszustandsklassen, mindestens zwei Wellenlagen und mehreren Kameras. Video, Ground Truth und Overlay passen framegenau zusammen. Seed reproduziert das Ergebnis. Keine Grossproduktion vor Abnahme.

### M2: Dataset

Kleine Pilotmenge wird generiert, validiert und ueber Szenenbedingungen analysiert. Automatische Tests pruefen leere/ungueltige Boxen, Labelbereiche, Zeitstempel, Sichtbarkeit und Train/Test-Leakage.

### M3: Pflicht-Fine-Tuning

Ein Open-Source-vortrainiertes Modell wird mit dokumentierten, trainierten Parametern auf dem synthetischen Trainingssplit finetuned. Eval gegen Baselines und auf zurueckgehaltenen Seeds/Bedingungen. Artefakte reproduzierbar abgelegt.

### M4: Dashboard und Demo

Lokales Replay kann Episode, IDs, Labels, Tracks und Scores inspizieren. Keine Live-Rettungsalarme. Demo laeuft aus gespeicherten Artefakten, ohne erneutes Training.

## 7. Risiken und Gegenmassnahmen

- **Sim-to-real-Luecke:** Aussagen strikt auf synthetische Verteilung beschraenken; variation und holdout tests verwenden.
- **Kuenstliche Bewegungsmuster/Labels:** Klassen als explizite Simulatorzustandsdefinition dokumentieren; Grenzfaelle und Uebergangszustaende vorsehen.
- **Wellenbewegung als Shortcut:** Lokale Wasserreferenz, mehrere Wellenfrequenzen/-richtungen, positive sichere Gegenbeispiele und Kamera-/Lichtvariation.
- **Colab-Unterbrechung:** Kleine Shards, deterministische Seeds, Resume-Checkpoints, Metadaten und periodische Sicherung.
- **Asset-/Checkpoint-Lizenzen:** Vor Verwendung dokumentieren; wenn Lizenz oder Zugriff unklar ist, nicht stillschweigend als frei/Apache bezeichnen.
- **Triangulation am bewegten Wasser:** Siehe [Kamera- und Triangulationssetup](docs/camera-triangulation.md); triangulierte Weltkoordinaten sind keine Ground Truth, falls Wasserbrechung, Okklusion oder schlechte Synchronisierung unberuecksichtigt bleiben.

## 8. Produktpfad (ab 2026-11-30)

Dieser Masterplan beschreibt den Simulationspfad (M0–M4). Die Erweiterung zum Assistenzsystem für feste Strandkameras auf echten Daten (Detektor, Tracking, Karte, Hinweise, Konsole, Lernschleife, Drohnen-Schnittstelle) steht in [docs/product-plan.md](docs/product-plan.md). Die Aufgaben dazu sind `ROADMAP.md` Phasen 6–14.

## 9. Naechster Umsetzungsschritt (historisch, M0)

In einer separaten Implementierungssession M0 beginnen: Colab-Preflight, Repo-Skelett, Physiktests und Blender-Einzelbild/kurze Episode. Danach Kamera- und Objektmassstab anhand der gerenderten Pixelgroessen festlegen und erst dann Dataset-Menge und Modellbudget dimensionieren.
