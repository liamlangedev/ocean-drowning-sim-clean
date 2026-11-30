# Produktplan: Assistenzsystem für Rettungsschwimmer an festen Strandkameras

Stand 2026-11-30. Dieser Plan beschreibt den Weg vom synthetischen Forschungsprototyp (Phasen 0–5) zu einem System, das an einem echten Strand getestet und mit echten Daten weitertrainiert werden kann. Die operativen Aufgaben, Abnahmekriterien und Nachweise stehen in [`ROADMAP.md`](../ROADMAP.md) ab Phase 6. Entscheidungen und Quellen stehen in [`decisions.md`](decisions.md).

## 1. Ziel und Grenzen

**Ziel:** Eine oder mehrere fest montierte Kameras (Rettungsturm oder Mast) beobachten den Badebereich. Das System erkennt und verfolgt Personen im Wasser, verortet sie auf einer Karte und weist den Rettungsschwimmer auf Personen hin, die er sich ansehen sollte. Der Hinweis nennt immer einen Grund, zum Beispiel „aus Sicht verloren seit 6 s“ oder „bewegt sich nicht, 40 m vom Ufer“. Später kann der Ort einer Person an eine Rettungsdrohne übergeben werden, die Rettungsmittel abwirft oder Livebild liefert.

**Grundsätze**

- **Assistenz, keine Diagnose.** Der Mensch entscheidet und löst jeden Einsatz aus. Das System alarmiert nicht selbstständig nach außen und steuert keine Drohne ohne Freigabe.
- **Echte Daten zuerst.** Detektion, Tracking und Fehlalarmraten werden auf echtem Material gemessen. Die Simulation ergänzt nur seltene Notlagen, die man real nicht filmen kann oder darf.
- **Ehrliche Zahlen.** Jede Metrik nennt ihre Datenquelle (synthetisch, Drohne real, Strand real, gestellt). Leistung in der echten Welt wird erst nach einem Feldtest behauptet.
- **Datenschutz von Anfang an.** Eigene Aufnahmen nur mit Genehmigung und Einwilligung. Gesichter werden verpixelt, die Speicherung ist minimal, Löschfristen sind festgelegt.

**Einsatzszenario v1:** Ostsee-Badestrand, Kamera 3–8 m hoch an Turm oder Mast, Badezone bis etwa 100 m vom Ufer, Tageslicht, Wellen bis etwa 1 m. Nacht, Brandung im Atlantik und Schwimmbäder gehören nicht zu v1.

## 2. Systemarchitektur

```
Kamera(s) RTSP/Datei ─► Frame-Grabber (Zeitstempel, Sync)
                         │
                         ▼
                 Personendetektor (Kacheln für kleine Köpfe)
                         │  Boxen + Konfidenz
                         ▼
                 Tracker (IoU + Kalman, Track-IDs, „verloren“-Zustand)
                         │
            ┌────────────┴─────────────┐
            ▼                          ▼
  Mehrkamera-Fusion             Risikosignal pro Track
  (Triangulation / Homografie   (Regeln: verloren, Stillstand, Distanz;
   → Weltposition, Karte)        später gelerntes Zeitmodell)
            └────────────┬─────────────┘
                         ▼
               Rettungsschwimmer-Konsole
   (Livebild, Karte, Personenliste, Hinweise mit Grund, Quittieren/Verwerfen)
                         │                         │
                         ▼                         ▼
            Feedback-Log → Labeling → Nachtraining   Einsatzziel (GeoJSON/MAVLink)
                                                    → Drohne, nur mit Freigabe
```

Was schon existiert und weiterverwendet wird:

| Baustein | Vorhanden | Weiterverwendung |
|---|---|---|
| Triangulation | `src/ocean_sim/triangulate.py` (`ray`, `triangulate`, `locate`) | Eingabe sind Detektorboxen statt Sim-Boxen |
| Bildmodell | `src/ocean_sim/auto_teachable.py` (`fit`, `predict_tracks`) | Zeitmodell pro Track (Phase 9) |
| Videomodell | `src/ocean_sim/train.py`, `video_model.py` (ViViT, Fine-Tuning mit Resume) | Ablation, Zeitmodell |
| Replay-Server | `src/ocean_sim/dashboard.py` (Byte-Range, API) | Grundlage der Konsole |
| Simulator | `scripts/blender_episode.py`, `physics.py` | seltene Notlagen, Domain-Gap-Studien |
| GPU | `scripts/kaggle_push.py` / `kaggle_runner.py` (2× T4) | Detektor-Training und Auswertung |

## 3. Datenregister

| Quelle | Inhalt | Perspektive | Lizenz | Zweck | Status |
|---|---|---|---|---|---|
| [MOBDrone](https://zenodo.org/records/5996890) (CNR-ISTI) | 66 Full-HD-Clips, 126.170 Frames, 113.408 Personenboxen mit `track_id`, Boxbreite Median 39 px | Drohne 10–60 m | CC BY 4.0 (Zenodo) | Detektion und Tracking kleiner Personen im Wasser | Annotationen geladen; Videos (5,5 GB) folgen |
| [SeaDronesSee](https://seadronessee.cs.uni-tuebingen.de) (Uni Tübingen) | über 54.000 Frames, über 400.000 Instanzen, Schwimmer, Boote | Drohne | Original noch nicht verifiziert; Roboflow-Spiegel nennt CC BY 4.0 | zweite Drohnenquelle für Detektion | Lizenz prüfen, bevor verwendet |
| [Gwangalli beach](https://universe.roboflow.com/pusan-national-university-xef1d/gwangalli-beach-detection) (Roboflow) | Klasse „Person-swimming“ | unklar | CC BY 4.0 laut Listing | mögliche Strandperspektive | Perspektive und Umfang prüfen |
| [RipVIS](https://huggingface.co/datasets/Haackz/RipVIS) | 184 Strandvideos, Rippströmungen segmentiert | Strand/erhöht | CC BY-NC 4.0 mit Zusatzbedingungen | nur Kontext (Hintergrund, Gefahrenzonen), keine Personenlabels | optional |
| Eigene Aufnahmen | Turmkamera, gestellte Szenarien | genau unser Einsatz | eigene, DSGVO-pflichtig | Validierung, Test, Feinabstimmung | Protokoll (Phase 6.4), Partner nötig |
| Simulation (`procedural-coast-v3`) | 4 synthetische Verhaltensklassen, exakte 3D-Wahrheit | Kamera-Cluster am Ufer | eigen | seltene Notlagen, Geometrie, Ablation | vorhanden |

**Befund:** Es gibt keinen offen lizenzierten Datensatz mit echten Ertrinkungssituationen aus fester Strandperspektive. Für Personenerkennung und Tracking im Wasser gibt es gute echte Daten aus Drohnenperspektive. Für die Strandperspektive und für Notlagen braucht das Projekt eigene, gestellte Aufnahmen. Deshalb misst jede Phase getrennt nach Datenquelle.

**Lizenzrahmen (Nutzerentscheidung):** Forschungs- und Schullizenzen (auch NC) sind erlaubt. Jede Quelle wird mit Version, URL, Lizenz und Prüfdatum in `decisions.md` geführt. Daten liegen unter `outputs/real/` und nie in Git.

**Splits:** Immer nach ganzen Videos beziehungsweise Aufnahmetagen, nie nach Frames. Ein fester realer Testsatz wird früh eingefroren und nie zum Training verwendet (Regressionstest für jedes neue Modell).

## 4. Protokoll für eigene Strandaufnahmen (Phase 6.4 / 14)

1. **Genehmigung:** Strandbetreiber oder Gemeinde, Rettungsdienst (DLRG oder Wasserwacht), gegebenenfalls Datenschutzbeauftragter. Schilder „Videoaufnahmen zu Forschungszwecken“ aufstellen.
2. **Teilnehmer:** Gestellte Szenarien nur mit ausgebildeten Rettungsschwimmern als Darsteller, schriftliche Einwilligung, Sicherungsperson im Wasser. Keine echten Notlagen provozieren.
3. **Hardware:** 1–3 Kameras (≥1080p, ≥25 fps, global synchronisiert über NTP/PTP oder Blitz-Marker), Montagehöhe und Position vermessen.
4. **Kalibrierung:** Intrinsik per Schachbrett, Extrinsik über Passpunkte (GPS-vermessene Bojen oder Markierungen). Damit gilt die Simulator-Kamerakonvention aus `docs/camera-triangulation.md` auch für echte Kameras.
5. **Szenen:** normales Schwimmen, Wassertreten, Spielen und Tauchen (wichtige Fehlalarm-Quelle), gestellte aktive Notlage, regungsloses Treiben. Dazu Distanzen 10–100 m, verschiedene Lichtlagen und Wellen.
6. **Labeling:** CVAT, Export im COCO-Format mit `track_id` (gleiches Format wie MOBDrone), Verhaltenslabel pro Track-Abschnitt. Zweitannotation auf einer Stichprobe misst die Übereinstimmung der Annotatoren.
7. **Datenschutz:** Gesichter verpixeln, bevor Daten das Aufnahmegerät verlassen. Rohdaten verschlüsselt, Zugriff nur fürs Projekt, Löschfrist festlegen.

## 5. Metriken und Abnahmewerte

| Ebene | Metrik | Gemessen auf |
|---|---|---|
| Detektion | AP50, Recall bei fester Präzision, Recall nach Boxgröße (<16, 16–32, 32–64, >64 px) | MOBDrone-Test, später eigener Strandtest |
| Tracking | IDF1, MOTA, ID-Wechsel pro Minute, Dauer bis zum Wiederfinden | MOBDrone (`track_id`), eigene Aufnahmen |
| Karte | Positionsfehler in m (Median/p90) gegen Passpunkte bzw. Sim-Wahrheit | Simulation (Median heute 0,12–0,18 m mit Sim-Boxen), eigene Aufnahmen |
| Hinweis | Recall gestellter Notlagen, Vorwarnzeit in s, Fehlhinweise pro Stunde und Kamera | gestellte Szenen, Langzeitaufnahmen normaler Badetage |
| System | fps, Ende-zu-Ende-Latenz, Laufzeit auf Laptop-GPU und Jetson | Livebetrieb |

Zielwerte werden nach der Zero-Shot-Messung (7.1) festgelegt und in der ROADMAP eingetragen. Vorher werden keine Zahlen versprochen.

## 6. Modellstrategie

1. **Detektor:** Start mit [RT-DETRv2-r18](https://huggingface.co/PekingU/rtdetr_v2_r18vd) (Apache-2.0, auf COCO trainiert, 20,2 M Parameter, in `transformers` enthalten). Erst Zero-Shot auf der COCO-Klasse „person“ messen, dann auf MOBDrone (und SeaDronesSee, falls die Lizenz passt) feinabstimmen. Kleine Köpfe: Bild in überlappende Kacheln teilen, Treffer zusammenführen (NMS). Ultralytics/YOLO ist wegen AGPL nicht die Standardwahl.
2. **Tracker:** eigener, kleiner IoU-plus-Kalman-Tracker im ByteTrack-Stil (zweistufige Zuordnung, auch Boxen mit niedriger Konfidenz). Expliziter Zustand „verloren“ mit Zeitstempel. Bei Ertrinken taucht der Kopf ab, deshalb ist „verloren“ das stärkste Signal in der echten Welt.
3. **Risikosignal v1 (regelbasiert, erklärbar):** verloren länger als T s im Wasser, Stillstand bei großer Distanz, Abdrift. Schwellen werden auf Langzeitaufnahmen so eingestellt, dass Fehlhinweise pro Stunde beschränkt sind.
4. **Risikosignal v2 (gelernt):** Zeitmodell auf Track-Crops (DINOv2-Merkmale aus `auto_teachable` oder ViViT aus `train.py`), trainiert auf Simulation und gestellten Szenen, kalibriert (Temperature Scaling). Es ergänzt die Regeln, ersetzt sie nicht.
5. **Sim-zu-Real:** Ablation „echt“, „echt + Sim“, „nur Sim“ auf echtem Test. Die Simulation bleibt nur, wenn sie auf echten Daten messbar hilft.

## 7. Konsole für Rettungsschwimmer

- Livebild aller Kameras mit Boxen und Track-IDs, Draufsicht-Karte mit Badezone, Distanzringen und Turm.
- Personenliste, sortiert nach Hinweisstufe. Jeder Hinweis zeigt Grund, Dauer, Ort und Kamera.
- Buttons **Quittieren** (gesehen, alles ok), **Einsatz** und **Fehlhinweis**. Jede Eingabe wird mit Zeit, Track und Bildausschnitt geloggt und ist die Grundlage der Lernschleife.
- Klare Kennzeichnung: „Assistenz, keine Diagnose“. Ausfall von Kamera oder Modell wird sichtbar gemeldet (Fail-Visible statt Fail-Silent).
- Replay-Modus für Training und Nachbesprechung. Läuft lokal ohne Cloud.

## 8. Lernschleife

Hinweise, Quittierungen und Fehlhinweise → automatische Auswahl unsicherer und falscher Szenen (Hard Negatives, z. B. Bojen, Möwen, Taucher) → Export nach CVAT → Labeling → Nachtraining auf Kaggle → Auswertung auf dem eingefrorenen realen Testsatz → nur bei Verbesserung neue Modellversion (versioniert mit Hash, Datenstand, Metriken). Kein Modell geht ohne Regressionstest in die Konsole.

## 9. Drohnen-Schnittstelle (später, nur Simulation)

- Einsatzziel = Weltposition aus der Karte, exportiert als GeoJSON und als MAVLink-Mission-Item (Wegpunkt plus Loiter).
- Test nur im Software-in-the-Loop-Simulator (PX4/ArduPilot SITL). Keine realen Flüge im Projekt ohne Genehmigung, Drohnenführerschein und Betreiber.
- Die Drohne fliegt nur nach ausdrücklicher Freigabe in der Konsole. Positionsunsicherheit (p90) wird mitgegeben.

## 10. Realistischere Simulation

- Menschen mit [MPFB/MakeHuman](https://static.makehumancommunity.org/mpfb.html) (Add-on GPL, erzeugte Modelle CC0): verschiedene Körperformen, Hauttöne, Badekleidung und Badekappen, geriggt für die vorhandene Bewegungslogik. Die Installation führt der Nutzer selbst aus (siehe `decisions.md`).
- Bewegungsvorlagen aus Beschreibungen von Rettungsdiensten (Instinctive Drowning Response) werden als Annahme gekennzeichnet, nicht als Fakt.
- Kamera wie im echten Einsatz: Turmhöhe 3–8 m statt 3,2 m Cluster, Ostsee-Licht, Bojen und Boote als Störer.
- Erfolg wird gemessen, nicht geschätzt: Verbessert Sim-Vortraining den Detektor oder das Risikosignal auf echtem Test?

## 11. Reihenfolge und Meilensteine

| Meilenstein | Inhalt (ROADMAP) | Ergebnis |
|---|---|---|
| R1 Echte Daten | 6.1–6.3 | Datenregister, MOBDrone ingestiert, Video-Splits, Lizenzen geprüft |
| R2 Echte Detektion | 7.1–7.4 | Zero-Shot- und Fine-Tuning-Zahlen auf echtem Test, Fehleranalyse |
| R3 Tracking und Karte | 8.1–8.3 | IDF1/MOTA real, Triangulation aus Detektorboxen, Kalibrierverfahren |
| R4 Hinweis und Konsole | 9.1, 10.1, 10.2 | Replay-Konsole mit erklärbaren Hinweisen, Laufzeit gemessen |
| R5 Lernschleife | 11.1–11.2 | Feedback → Nachtraining → Regressionstest automatisiert |
| R6 Feldtest-bereit | 6.4, 14.1–14.3 | Genehmigungen, Aufnahmetag, erste echte Strandzahlen |
| R7 Erweiterungen | 9.2, 12, 13 | gelerntes Risikomodell, Drohnen-SITL, realistischere Sim-Menschen |

## 12. Risiken

| Risiko | Gegenmaßnahme |
|---|---|
| Drohnen- und Strandperspektive unterscheiden sich stark | eigene Strandaufnahmen früh; Messung getrennt nach Perspektive |
| Köpfe in 80–100 m Entfernung sind nur wenige Pixel groß | Kacheln, höhere Auflösung oder Tele-Kamera, Distanzgrenze ehrlich angeben |
| Keine echten Notfalldaten | gestellte Szenen, Simulation; Behauptungen nur für das, was gemessen wurde |
| Zu viele Fehlhinweise führen dazu, dass Rettungsschwimmer sie ignorieren | Budget für Fehlhinweise pro Stunde als Abnahmekriterium, Gründe anzeigen |
| Datenschutz und Akzeptanz | Verpixeln am Gerät, Einwilligung, minimale Speicherung, transparente Schilder |
| Lizenzen | Register und Prüfdatum, keine AGPL-Abhängigkeit im Kern |

## 13. Nicht als Fakt voraussetzen

- Dass Drohnen-Trainingsdaten ohne Anpassung auf Strandkameras übertragbar sind.
- Dass synthetische Verhaltensklassen echte Notlagen abbilden.
- Dass ein „verloren“-Signal Ertrinken bedeutet. Es bedeutet nur „bitte hinsehen“.
- Dass Zahlen aus gestellten Szenen für echte Badetage gelten.
