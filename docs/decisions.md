# Entscheidungen und offene Punkte

## Aktuelle M1–M3-Umsetzung

Der Nutzer hat den isolierten MPFB-/MakeHuman-Download, das lokale Asset-Setup und kleine Renderproben ausdrücklich freigegeben (Antwort auf die konkrete Freigabeabfrage). Die frühere Installationssperre ist für diesen begrenzten Schritt aufgehoben; keine globale Blender-Installation, keine neue Datenproduktion und kein Training vor visueller Abnahme. Quellstand und Asset-Lizenzen werden separat geprüft, generierte Assets bleiben unter ignoriertem `outputs/`. M1 wird priorisiert; unabhängige M2/M3-Fixes werden in isolierten Arbeitskopien vorbereitet und nur vom Integrationsagenten auf `main` übernommen.

## Festgelegt

**M1-Iteration Coastal:** Das geprüfte MPFB-Rig bleibt erhalten. Die neue Körperraum-Bewegungsbibliothek und Gischt aus der gerenderten Handpose werden opt-in getestet; Standardrenderer, Kamera-Setup und Szenenwahrheit bleiben unverändert. Der Vorher/Nachher-Vergleich hat identische Kamera-/Renderparameter. Synthetische Bewegungsverbesserung am Rig ist kein Nachweis besserer Erkennung. Ergebnisse und offene Abnahme stehen in [V4-Renderabnahme](render-quality-v4.md).

**M1-Optik:** Gepackte CC0-UV-Masken des bereits geprüften MPFB-Quellstands und ein eigenständiges, mit dem vorhandenen Rig deformiertes Kleidungsmesh ersetzen im neuen Rezept den rein eingefärbten Körper. Die Nahaufnahme ist nur eine optische Prüfansicht; die reguläre Dreikamera-Kalibrierung und das Verfahren der Stichprobenlabels bleiben maßgeblich. Keine automatisierte Freigabe.

| Thema | Entscheidung |
|---|---|
| Anwendungsdomäne | Synthetische Meeresszenen, Kueste als Kamerastandort |
| Rechenumgebung | Colab: CPU, T4-GPU oder v5e-1-TPU verfügbar; keine A100. CPU für Blender, T4 als CUDA-Ziel für den optionalen PyTorch-Smoke. TPU wird im aktuellen Code nicht verwendet. |
| Engine | Blender headless, skript- und seedgesteuert |
| Trainingsdaten | Phasen 0–5: vollsynthetisch. **Ab Produktpfad (Phase 6+, 2026-11-30): echte Daten zuerst**, Simulation als Ergänzung für seltene Notlagen |
| Fine-Tuning | Mindestens ein vortrainiertes Open-Source-Modell wird auf Projektdaten finetuned und dokumentiert |
| Kameras | Simuliertes kompaktes Dreikamera-Cluster; 2.4 m als Startbasis, zwei Kameras fuer Stereo, dritte Ansicht fuer Redundanz |
| Dashboard | Sekundaer; lokales Replay-/Debug-UI nach dem ML-Kernpfad |

## Zwischenstand 2026-11-30

- Das Colab-Notebook wird als `.ipynb` versioniert und direkt hochgeladen bzw. vom veröffentlichten Branch geöffnet. Keine manuelle Zellmontage im Browser.
- Betreiberpriorität: Pipeline zuerst lokal bauen, Colab-Abnahme nachziehen. Deshalb werden nachgelagerte Werkzeuge entwickelt, bevor Gate 0 vollständig abgenommen ist. Datenproduktion über den Pilot hinaus und belastbare Trainingsergebnisse bleiben an die jeweiligen Gates gebunden; unverifizierte Aufgaben werden nicht abgehakt.
- **Teachable Machine** ist eine manuelle Vierklassen-Bildbaseline auf Actor-Crops mit Wasserkontext. Nur Train-Bilder werden hochgeladen; Val/Test bleiben nach Episode und Seed getrennt. Bildexport, importierbare Beispiellisten und Auswertungsanleitung gehören zur Pipeline. Der Browserlauf selbst ist manuell. Die Bildbaseline ersetzt weder zeitliche Clips noch das Pflicht-Fine-Tuning des Video-Backbones.
- Nach Feedback zur groben ersten Darstellung: 720p, horizontnahe Kamera, Wasserband 56 %, prozedurale Himmelsbeleuchtung, feinere Wasser-Normalen und gegliederte Rigs. [CI 46470923084](https://github.com/liamlangedev/ocean-drowning-sim/actions/runs/46470923084), `coast-720p-demo`: echter Cycles-Render, keine Raster-Vorschau. Anatomie, Bewegungen und Wasser bleiben stilisiert. Das erste 720p-Sample prüft Komposition/Labels; kein fotorealistisches Qualitätsversprechen.
- **Optik v3 (`procedural-coast-v3`)** nach Nutzerfeedback „sieht nicht gut aus“ zum ersten 720p-Sample: Wasser ist jetzt ein geschlossener, brechender Körper (IOR 1.333) mit Volumenabsorption/-streuung statt einer matten Fläche. Dazu kommen vierlagige, animierte Kräuselnormalen, entfernungsabhängige Rauheit, seltene Schaumkronen, Nishita-Himmel mit Wolkendecke, dunstige Landzungen am Horizont, glatte (Subdivision) nasse Körper, ein Kraul-Armzyklus und sinkende Beine bei Liegenden. Schattenstrahlen durchqueren die Wasseroberfläche ungebrochen (kein Kaustik-Solver), damit untergetauchte Haut belichtet bleibt. Auswahlkriterium war die visuelle Plausibilität im 720p-Vollbild, keine physikalisch exakte Optik.
- **Physik-Änderung mit v3:** `swimming` Kopftiefe `0.13+0.05·sin` → `−0.005+0.035·sin` m bei Neigung 1.42 rad; `passive_drowning` Start `+0.055` → `−0.025` m. Vorher lagen Rumpf und Rücken sichtbar über der Wasserlinie. Labels und Kinematik-Features ändern sich dadurch. Ergebnisse des ersten Pilots und der v2-Sample sind mit v3 nicht direkt vergleichbar.
- **Gischt** um Personen ist ein reiner Render-Effekt. Sie wird aus der Armgeschwindigkeit und der Kopfnähe zur Oberfläche berechnet und ist für die Label-Raycasts unsichtbar (`hide_viewport`). Sie korreliert physikalisch plausibel mit aktiven Klassen und ist damit ein möglicher Bild-Shortcut. Ablationen und Fehleranalyse müssen das berücksichtigen.
- **720p-Pilot in CI:** acht Runner rendern je eine Episode (`hd-render`, Shard i/8), `hd-merge` validiert ohne Blender per Resume und erzeugt Manifest, Baselines, Kontaktbogen und Teachable-Machine-Export (`hd-pilot`). Cycles 8 Samples mit adaptivem Sampling und OIDN-Denoiser. Lokal etwa 23 s pro 720p-Frame bei 8 Threads.
- **Automatische Teachable-Machine-Variante** (Nutzerwunsch, vorläufig bis zum manuellen Browserlauf): `python -m ocean_sim.auto_teachable <teachable-machine-ordner> --output …` trainiert nur auf `train/`. Rezept wie TM Standard-Bildmodell: eingefrorener Backbone, Dense 100 → Softmax, Adam lr 0.001, 50 Epochen, Batch 16. Backbone [`facebook/dinov2-small`](https://huggingface.co/facebook/dinov2-small) @ `ed25f3a3`, Apache-2.0. MobileNet-HF-Checkpoints nicht genutzt (Lizenz `other`). Vorhersage-CSVs im selben Format wie beim manuellen Lauf, Bewertung über `teachable evaluate`.
- **Kaggle-GPU** (`scripts/kaggle_push.py`, privates Skript mit eingebettetem Commit-ZIP): 2× T4, Blender OptiX via `OCEAN_CYCLES_DEVICE=gpu`, Stage `train` für vorgerenderte Pilot-Datasets. GPU nur bei telefonisch verifiziertem Kaggle-Konto.
- **Präsentation:** `scripts/build_presentation.py` (Scroll-Seite) und `scripts/build_deck.py` (Pitch-Deck, 14 Folien) erzeugen aus dem Pilot eigenständige HTML-Seiten unter `outputs/`. Schrift: [Inter](https://github.com/rsms/inter) 4.x, SIL Open Font License 1.1, eingecheckt unter `src/ocean_sim/ui/fonts/` samt Lizenztext. Problemzahl im Deck: über 300.000 Ertrinkungstote 2021 laut [WHO Global status report on drowning prevention 2024](https://www.who.int/publications/i/item/9789240103962). Das ist Kontext, keine Aussage über die Wirksamkeit des Projekts.
- **Einheitliche Oberfläche (2026-12-06, Nutzerwunsch):** Stranddemo, Wache und Replay-Dashboard teilen ein Designsystem unter `src/ocean_sim/ui`. `tokens.css` ist die einzige Quelle für Farben, Typografie, Abstände, Radien, Schatten und Bewegung; `base.css` enthält Reset, Layout und Komponenten (Karten, Buttons, segmentierte Steuerung, Schrittliste, Badges, Tabellen, Formulare, Hinweise, Medienbühne, Overlays); `ui.js` liefert DOM- und Format-Helfer. Die App-Stylesheets (`station.css`, `review.css`, `style.css`) enthalten nur Seitenlayout und keine Farbwerte. Regeln, die die Tokens festhalten: Textfarben erreichen mindestens 4,5:1 auf ihrer Fläche; Abstände folgen einem 4-px-Raster; Fließtext ist auf 70 ch begrenzt; jede Schaltfläche ist mindestens 44 px hoch; Fokus ist immer sichtbar; Bewegung respektiert `prefers-reduced-motion`. Die Schriftdatei ist deshalb von `assets/fonts/` nach `src/ocean_sim/ui/fonts/` verschoben, damit die lokale Server-Auslieferung über eine einzige Allow-List (`src/ocean_sim/ui.py`) läuft.
- **Pipeline-Erklärseite (2026-12-06, Nutzerwunsch):** `docs/pipeline.html` erklärt die Kette in drei Gruppen (Erzeugen, Messen, Entscheiden) und elf Stufen mit Flussdiagramm, je einem Schema pro Stufe, Artefakttabelle, Betriebsarten, Grenzen und Glossar. Alle Grafiken sind Inline-SVG und verwenden ausschließlich Design-Tokens. Die lokalen Server liefern die Seite unter `/pipeline.html` aus; der Stationsbau schreibt die Pfade für den Demo-Ordner auf `ui/` um. Die Inhalte sind aus `PLAN.md`, `docs/data-schema.md`, `docs/camera-triangulation.md`, `docs/decisions.md` und `ROADMAP.md` übernommen und nennen keine Werte, die dort nicht belegt sind.
- **Triangulation und Rettungsschwimmer-Karte** (Nutzerwunsch): `python -m ocean_sim.triangulate <dataset> --output …` schätzt pro Frame und Person die 3D-Position als Kleinste-Quadrate-Schnittpunkt der Sichtstrahlen durch die Boxmitten aller kalibrierten Kameras, in denen die Person sichtbar ist (mindestens zwei, sonst `insufficient_views` statt einer Position). Die Simulator-Wahrheit dient nur der Fehlermessung. Auf dem v3-720p-Pilot: Median-Lagefehler je Episode 0,12–0,18 m, 90 %-Wert 0,33–0,41 m, Abdeckung 93–94 %. Grenzen: Die Boxen stammen aus der Simulation statt aus einem Detektor, die Wahrheit ist die Kopfposition und der Referenzpixel die Boxmitte, und die 2,4-m-Basis ist nur für den 14–17-m-Debugmaßstab geprüft (siehe [Kameradokument](camera-triangulation.md)). Die Karte im Deck zeigt Entfernung und Richtung relativ zu C-M und markiert „zuletzt gesehen“, wenn eine Person in weniger als zwei Kameras sichtbar ist.
- **Deck:** englisch, Strand-Thema mit flachen Farben, Nahaufnahmen der Personen. `blender_episode.py --closeup KAMERA:x0,y0,x1,y1:3` rendert nur den Personenausschnitt in dreifacher Auflösung (gleiche Szene, gleiche Labels); ohne diese Frames skaliert der Generator das 720p-Video hoch.
- Render-Smoke: offizielles [Blender 4.5.3](https://download.blender.org/release/Blender4.5/), [SHA-256](https://download.blender.org/release/Blender4.5/blender-4.5.3.sha256); Cycles/CPU als portabler Pfad, EEVEE bei funktionierendem EGL. Keine externen Assets.
- Modell-Smoke-Kandidat (noch nicht final angenommen): [`google/vivit-b-16x2-kinetics400`](https://huggingface.co/google/vivit-b-16x2-kinetics400/blob/8a7171a57f79b9aaa58bc8d977c002a0ea0f0d42/README.md) (`8a7171a57f79b9aaa58bc8d977c002a0ea0f0d42`). Die Modellkarte kennzeichnet den Checkpoint als **MIT**; [Transformers-Code: Apache-2.0](https://github.com/huggingface/transformers/blob/v4.57.6/LICENSE). Gewichte werden nicht verteilt und beim Laden per SHA-256 geprüft. Testform `1×16×3×112×112`, nur letzter Backbone-Block plus neuer Kopf trainierbar. VideoMAE-base und TimeSformer-base wurden für diesen Pfad nicht gewählt: ihre Modellkarten verlangen CC BY-NC 4.0.

## Umfangsänderung Produktpfad (2026-11-30)

Der Nutzer will das Projekt zu einem Produkt machen, das Rettungsschwimmer unterstützt und potenziell automatisierte Rettungsdrohnen. Es soll auf echten Daten gebaut werden, nah an der Realität, in der echten Welt testbar und weitertrainierbar. Der Pitch wurde verworfen. Ausführlicher Plan: [product-plan.md](product-plan.md). Aufgaben: `ROADMAP.md` Phasen 6–14.

Antworten des Nutzers (Abfrage 2026-11-30):

| Frage | Entscheidung |
|---|---|
| Einsatz | **Feste Strandkameras** (Turm/Mast) |
| Lizenzen | **Nur Forschung/Schule**: Forschungs- und NC-Lizenzen erlaubt, keine kommerzielle Nutzung geplant |
| Echte Daten | **MOBDrone herunterladen** (Videos 5,5 GB und Annotationen, unter `outputs/real/`, nicht in Git; die 243 GB Einzelbilder nicht) |
| Priorität | **Echte Erkennung zuerst**: Personendetektion und Tracking, gemessen auf echtem Material |

Datenquellen (Details und Status in `product-plan.md` §3, künftig `docs/data-register.md`):

- [MOBDrone](https://zenodo.org/records/5996890), Zenodo-Record 5996890, **CC BY 4.0** (auf Zenodo geprüft 2026-11-30). `annotations_person_coco_classes.json` geladen: 126.170 Bilder, 113.408 Personenboxen, 66 Clips, Boxbreite p10/p50/p90 = 21/39/66 px, `attributes.track_id` vorhanden. Drohnenperspektive (10–60 m), nicht die Zielperspektive.
- SeaDronesSee: nur ein Roboflow-Spiegel nennt CC BY 4.0, das Original ist nicht geprüft. Bis zur Prüfung nicht verwenden.
- Gwangalli beach (Roboflow, Klasse „Person-swimming“, CC BY 4.0 laut Suchergebnis). Seite gab 403 zurück, Perspektive und Umfang sind unklar.
- RipVIS: CC BY-NC 4.0 mit Weitergabebeschränkung, nur Rippströmungen. Höchstens Kontext.
- **Befund:** Es gibt keinen offen lizenzierten Datensatz echter Ertrinkungssituationen aus fester Strandperspektive. Notlagen werden deshalb gestellt aufgenommen (mit Einwilligung und Rettungsschwimmern) oder simuliert. Zahlen werden immer nach Quelle getrennt.

Weitere Festlegungen:

- **Detektor-Start:** [RT-DETRv2-r18](https://huggingface.co/PekingU/rtdetr_v2_r18vd), Apache-2.0 laut Modellkarte, COCO, 20,2 M Parameter. Revision und Hash werden bei 7.1 gepinnt. Ultralytics/YOLO ist wegen AGPL-3.0 nicht die Standardwahl.
- **Tracker:** eigene, kleine Implementierung (IoU plus Kalman, ByteTrack-Stil) ohne neue schwere Abhängigkeit.
- **Hinweise sind erklärbar und regelbasiert zuerst** („verloren seit X s“). Gelernte Modelle ergänzen sie. Der Mensch entscheidet, Drohnen nur in SITL und nur nach Freigabe.
- **Realistische Menschen (MPFB 2.0.18, Add-on GPL-3.0-or-later, erzeugte Modelle CC0):** Die Installation in ein isoliertes Blender-Profil unter `.tools/` wurde vom Berechtigungssystem von Claude Code abgelehnt und wird nicht umgangen. Der Nutzer führt den Download selbst aus (erwartete SHA-256 `c075b3e9b94b8e5556a5f03f4653602d02ea306de08126e8f55ed6dee28a2dad`). Bis dahin ist ROADMAP 13.1 `[!]`.
- Phasen 0–5 bleiben gültig. Ihre offenen Punkte blockieren den Produktpfad nicht (Begründung: Nutzerpriorität, und der Produktpfad baut auf echten statt auf synthetischen Daten).

## MOBDrone-Fine-Tuning: Diagnose vor einem weiteren Volltraining (2026-12-01)

- Bei Score-Floor 0,05 liegt der Kachel-AP50 nach 8 Epochen auf Val leicht unter Zero-Shot (0,2587 vs. 0,2753), auf dem bereits ausgewerteten Test aber höher (0,2682 vs. 0,1252). Nach 16 Epochen fällt der AP50 auf 0,0030/0,0012 trotz weiter sinkendem Loss. Der 8-Epochen-Checkpoint ist daher nicht pauschal gescheitert; die Ursache des späteren Einbruchs ist offen. Der bereits gemessene Test entscheidet nicht über die Lernrate.
- `ocean_sim.detect_probe` vergleicht auf Kaggle die alten Lernraten 1e-4/1e-5 (Rest/Backbone) mit 1e-5/1e-6. Beide Läufe starten vom gleichen vortrainierten Checkpoint, verwenden dieselben Train-Kacheln und laufen zwei kurze Epochen ohne Warmup. Die Val-Flüge bleiben getrennt; AP50, Recall und Scores werden vor dem Training und nach jeder Epoche gemessen. Ein Score-Floor von 0,005 zeigt, ob bei 0,05 vor allem niedrig bewertete Treffer abgeschnitten werden. Die Stichprobe ist diagnostisch, keine vollwertige Abnahme.
- Die nächste Entscheidung fällt nach Val: Ein Kandidat muss den Zero-Shot-Vergleich auf Val bestehen. Ein weiterer längerer Lauf braucht Zwischenvalidierung, Auswahl des besten Val-Checkpoints und einen Abbruch bei Verschlechterung. Ein besserer Loss allein reicht nicht. Kein automatischer Folgelauf.

## Umfang der Vorführung (2026-12-01)

Auf Nutzerwunsch besteht die Vorführung aus den Strandsimulationen, den synchronen Ansichten links, mittig und rechts sowie dem manuellen Teachable-Machine-Bildprojekt. Der vorbereitete Download enthält die vier Klassen des Simulators und ausschließlich Trainingsbilder. Die Diagnose des früheren Detektorpfads endete auf Kaggle mit `CANCEL_ACKNOWLEDGED`.

## Varianten und Personenerkennung (2026-12-01)

Acht zusätzliche Raster-Vorschauen variieren die Besetzung und Bewegungsprofile unabhängig von den vier Klassen des Pilotmodells. YOLOX-S liefert Personenboxen auf den zugeschnittenen Kamerabildern. Der Tracker verarbeitet diese Boxen pro Kamera. Die Positionsschätzung verwendet weiterhin kalibrierte Kameras und Simulatorboxen mit bekannten IDs. Die Modellkarte des [OpenCV Model Zoo](https://huggingface.co/opencv/object_detection_yolox/tree/78c368f74ce73ee28fc7a1be418a598c71b58b52) führt die ONNX-Dateien unter Apache 2.0. Der Inferenzcode prüft vor dem Laden deren SHA-256-Wert.

## Wasserband als Frame-Quelle (2026-12-01)

Das optionale Medienprofil `water-frames` rendert den zugeschnittenen Sensorbereich direkt und speichert verlustfreie PNGs statt Clean-, Degraded- und Overlay-MP4. Kamera-Hauptpunkt und Annotationen werden in das Ausschnittskoordinatensystem verschoben; die Pixelgröße einer Person bleibt gleich. Der Altpfad und dessen Abnahmetests bleiben unverändert verfügbar. Preview-Szenen sind der schnelle Standard von `build_variants.py`, Cycles bleibt ein bewusster Renderauftrag.

Lokaler Vergleich `outputs/frame-smoke-v1/` bei 640×360 nominal, zwei Zeitpunkten, drei Kameras, Cycles 1 Sample: **22,108 s** (640×202-Wasserband, 6 PNGs) gegenüber **59,642 s** (Vollbild plus historischer Videoexport), reproduzierte 24 Boxen mit weniger als 1e-10 px Abweichung nach Koordinatenversatz. Das ist eine Kleinmessung der kombinierten Render-/Exportzeit, kein allgemeiner Durchsatzvorteil. Die PNGs benötigen mehr Speicher als H.264; ein kompaktes Frameformat braucht einen separaten Vergleich der Detektions- und Trainingsqualität. Kein neues Training oder Benchmark-Split geändert.

## Ein-Befehl-Visionlauf (2026-12-01)

Auf Nutzerwunsch wird der reproduzierbare Durchlauf vor Detektor-Tuning priorisiert. Der kleine Raster-Pilot ist der Standard von `scripts/run_vision.py`. Hochwertiger Blender-Render ist explizit wählbar. YOLOX-S und Tracking arbeiten je Kamera; Kartenpositionen bleiben aus Simulatorboxen berechnet, solange Ansichten nicht auf Basis der Detektionen verknüpft werden. Das optionale Replay wird nur nach funktionierendem Pilot, Inferenz und Track-Export erstellt. Der Kurzbericht kennzeichnet Trefferzahlen als synthetischen Referenzvergleich. Ausgegebene Inferenz- und Track-Dateien ändern den Dataset-Hash nicht. Teachable Machine ist ein manueller Zusatzversuch, kein automatisches Training.

## Wache: lokale MP4-Sichtung (2026-12-02)

Für den nächsten End-to-End-Schritt zunächst eine einzelne Turmkamera; Eingabe ist ausschließlich ein lokales MP4 und ein manuell gesetztes Wasserrechteck. `watch_video.py` verarbeitet ausgelesene Präsentationszeitstempel, YOLOX-S und den bestehenden Tracker. Nur eine zuvor bestätigte Spur, zuletzt innerhalb der Zone und abseits ihrer Ränder, kann einen Spurverlust-Hinweis auslösen. Normaler Dateischluss verlängert keine Spurverlust-Zeit. Ein Inferenz- oder Lesefehler stoppt die Auswertung und unterdrückt Hinweise aus dem unvollständigen Lauf. Die Konsole ist auf Loopback beschränkt; Entscheidungen bleiben im lokalen JSON-Protokoll. Keine Simulatorlabels, Mehrkamera-Karte, Alarmierung oder Feldtauglichkeitsaussage. RTSP und Mehrkamera-Zuordnung folgen separat.

## Lokale Zuverlässigkeit statt neuer Features (2026-12-07)

Auf Nutzerwunsch werden während der Kaggle-Warteschlange kleine lokale Zuverlässigkeitsfehler vor neuen Features priorisiert. Der tatsächliche UI-Rework mit der uncommitteten Erkennungsdemo liegt unter `/tmp/kilo/ods-ui-rework`; die ältere Desktop-Kopie ist nicht dessen Quellstand. Bestehende Änderungen bleiben erhalten.

- Konfigurationsprüfung: JSON-Wurzeln wie `null`, `true` oder Zahlen werden als verständlicher Validierungsfehler (`scene: Objekt erwartet`) zurückgewiesen, bevor optionale Schlüssel gelesen werden.
- JSON-Speicherung: Jeder Schreibvorgang erhält eine eigene temporäre Datei im Zielverzeichnis und ersetzt das Ziel atomar. Gleichzeitige Schreiber erzeugen kein gemeinsames `.pending`-Rennen; bei fehlgeschlagenem Ersetzen bleibt die alte Datei erhalten und die temporäre Datei wird entfernt. Bei gleichzeitigem Ersetzen gewinnt weiterhin der letzte Schreiber; keine Transaktion zum Zusammenführen von Änderungen und keine Zusage zur Dauerhaftigkeit bei Stromausfall.
- Nachweis: Beide Fehler vor dem Fix reproduziert; sechs Regressionstests in `tests/test_config.py`; gesamte vorhandene Suite mit 55 Tests bestanden, zusätzlicher Test mit 100 Speichervorgängen auf vier Threads ohne Restdateien. Kein Modelltraining, keine neuen Gewichte und keine Änderung der Datensplits oder UI.

## Kaggle für die M1-Qualitätsprobe (2026-12-07)

Der bestehende GPU-Runner bekommt eine separate, begrenzte Stage für eine synthetische V4-Vorschau. Das Git-Archiv bindet den Runner und das Rezept an eine Revision. Das gepinnte `.blend` bleibt außerhalb von Git; der Runner prüft es beim Einhängen per SHA-256. Vor einer Einreichung muss die Kaggle-Metadatenabfrage die exakte Dataset-ID und private Sichtbarkeit bestätigen. Vorbereitung und lokale Prüfungen starten keinen Kaggle-Auftrag. Auch die bestätigte Figurenoptik ist keine Freigabe für Batchrender oder Training.

## Noch offen fuer M0/M1

- Welche Colab-GPU ist tatsaechlich verfuegbar und wie viel Zeit pro Session ist realistisch?
- Blender-Version und Render-Backend, die in der gewaehlten Colab-Runtime stabil funktionieren.
- Konkreter Video-Backbone/Checkpoint nach Lizenz-, Speicher- und Verfuegbarkeitspruefung.
- Ziel-FPS, Clipdauer, Zahl der Klassen-Transitions und Renderauflosung.
- Meer-Szenenparameter und deren sinnvolle Bereiche fuer die beabsichtigte visuelle Schwierigkeit.
- Ob das Dataset Einzelkamera oder synchronisierte Mehrkamera-Clips als primaere Eingabe nutzt. Startempfehlung: Daten fuer drei Ansichten speichern, zuerst ein Modell auf einer Ansicht trainieren und Multi-View als Ablation behandeln.
- Finale Kamera-FOV/ROI: aus Blender-Projektion und Zielpixelgroesse ableiten, nicht aus angenommener realer Reichweite.
- Welche Datenformate bei der Pilotmenge in Colab am performantesten und am einfachsten resumierbar sind.

## Nicht als Fakten voraussetzen

- Dass bestimmte Wellenbewegungsfrequenzen oder sichtbare Verhaltensmerkmale reale Notlagen universell kennzeichnen.
- Dass eine gegebene Distanz stets eine bestimmte Bounding-Box-Pixelgroesse ergibt.
- Dass Colab Blender-Rendering auf der GPU schneller oder ueberhaupt verfuegbar macht.
- Dass eine bestimmte Modell-ID/Checkpoint-Bezeichnung verfuegbar oder unter Apache 2.0 lizenziert ist.
- Dass synthetische Testguete reale Erkennungsguete belegt.
