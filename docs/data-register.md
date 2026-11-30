# Datenregister (echte Daten)

Jede reale Quelle mit Herkunft, Lizenz, Prüfdatum und Zweck. Daten liegen unter `outputs/real/<quelle>/` und **nie in Git**. Eine Quelle wird erst verwendet, wenn ihre Lizenz **am Original** geprüft ist. Lizenzrahmen laut Nutzer: Forschung/Schule, NC erlaubt (`decisions.md`, 2026-11-30).

| Quelle | Status | Lizenz (geprüft am Original) | Perspektive | Zweck |
|---|---|---|---|---|
| MOBDrone | **verwenden** | CC BY 4.0, Zenodo-API `metadata.license.id = cc-by-4.0`, 2026-11-30 | Drohne 10–60 m | Detektion und Tracking von Personen im Wasser |
| SeaDronesSee | nicht verwenden, bis geprüft | nur ein Roboflow-Spiegel nennt CC BY 4.0 | Drohne | zweite Detektionsquelle (ROADMAP 6.3) |
| Gwangalli beach (Roboflow) | nicht verwenden, bis geprüft | laut Suchergebnis CC BY 4.0, Seite gab 403 zurück | unklar | mögliche Strandperspektive (6.3) |
| RipVIS | nur Kontext | CC BY-NC 4.0 plus Weitergabebeschränkung (Hugging Face) | Strand | Rippströmungen, keine Personen |
| Eigene Aufnahmen | geplant | eigene, DSGVO | feste Strandkamera | Validierung und Test am Zielort (6.4/14) |

## MOBDrone

- **Herkunft:** [Zenodo 5996890](https://zenodo.org/records/5996890), DOI 10.5281/zenodo.5996890, CNR-ISTI. Zitat: Cafarelli et al., *MOBDrone: a Drone Video Dataset for Man OverBoard Rescue*, ICIAP 2022.
- **Geladen (2026-11-30):** `MOBDrone_videos.zip` (5,455,391,169 B, MD5 `250c19fdd6fb0b5aa5fa43e5ad140306` = Zenodo; SHA-256 `36d4f6788970a92c38b0be62f4222bfe9d0b971fd9d73e96d7272b080d92513d`) und `annotations_person_coco_classes.json` (MD5 `c3c97f5518440489e686b63525fb6d3e` = Zenodo). Die 243 GB `images.zip` werden nicht geladen, Frames kommen aus den Videos.
- **Inhalt:** 66 Videos, 1920×1012, 29,97 fps, zwei Aufnahmetage (0804, 0915), 49 Flüge, Flughöhe 10–60 m. 126.170 annotierte Frames, 113.408 Personenboxen mit `track_id`; 48.805 Frames ohne Person.
- **Befunde beim Ingest:**
  - Die Videodatei `DJI_0915_0007_40.mp4` heißt in den Annotationen `DJI_0915_0007_40m` (Alias in `ocean_sim.real.SOURCES`).
  - `DJI_0804_0017_40m` hat 1593 Videoframes, aber nur 1589 annotierte. Die letzten 4 gelten als nicht annotiert, nicht als leer.
  - Mit `_1/_2/_3` markierte Clips sind Teile desselben Flugs. Der Split gruppiert deshalb nach Flug (`DJI_<Tag>_<Nr>`).
  - Gelabelt ist jede **Person**, auch auf Booten und am Strand, ohne Attribut „im Wasser“. Das ist für Rettungsszenen wichtig: Für Hinweise muss später „im Wasser“ aus Position oder Segmentierung bestimmt werden.
  - Die Boxen sind eng, per Vergrößerung stichprobenartig geprüft.
  - 1.332 von 113.408 Boxen (1,2 %) haben keine `track_id`. Sie sind Einzelbild-Annotationen, die meisten aus `DJI_0804_0004_20m` (736). In den Tracking-Metriken gelten sie als eigene Ein-Frame-Tracks.
  - Track-Boxen sind teils interpoliert und hinken bewegten Personen hinterher (bis etwa 20 px), Schwimmerboxen schließen Beine und Flossen unter Wasser ein. Deshalb gibt es zusätzlich zur Hauptmetrik AP50 eine Nebenansicht bei IoU ≥ 0,3.
- **Split** (`python -m ocean_sim.real ingest`): ganze Flüge pro Split, je Höhenband ausgeglichen. Gewählt wurde der Seed mit dem besten `split_score` aus 0–255 (Frame-Anteile plus Boxgrößen-Mix, **nur Label-Statistik**). Ergebnis: Seed 164.

| Split | Videos | Flüge | Frame-Anteil | Boxen | <16 / 16–32 / 32–64 / ≥64 px | Höhen | Tage |
|---|---|---|---|---|---|---|---|
| train | 43 | 32 | 71 % | 79.883 | 7 / 32 / 51 / 9 % | 10–60 m | beide |
| val | 11 | 8 | 13 % | 17.609 | 0 / 32 / 53 / 15 % | 20–60 m | beide |
| test | 12 | 9 | 16 % | 15.916 | 0 / 32 / 52 / 16 % | 20–60 m | beide |

  Grenze: Fast alle Boxen unter 16 px stammen aus einem Flug (`DJI_0804_0014`), der in Train liegt. Sehr kleine Personen sind deshalb mit MOBDrone-Val/Test nicht messbar. Dafür braucht es SeaDronesSee oder eigene Aufnahmen.
- **Nicht übertragbar:** Drohnenperspektive von oben, nicht die schräge Sicht einer Turmkamera. Zahlen gelten als `real-drohne`.
