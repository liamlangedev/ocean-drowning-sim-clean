# Synthetisches Dataset · Schema v1

## Struktur

```text
pilot/
  manifest.json                       # erst bei allen geplanten Episoden
  manifest.shard-000.json             # darf partial=true sein
  build.shard-000.json                # Bytes, Laufzeit, Resume pro Episode
  episodes/ep-00000200/
    episode.json                      # Setup, Kalibrierungen, Stream-Verweise
    config.json                       # Eingabe des Renderers
    labels.jsonl                      # genau eine JSON-Zeile pro Frame
    videos/C-M-clean.mp4              # H.264, RGB-Quelle
    videos/C-M-degraded.mp4           # deterministischer Sensorpfad
    videos/C-M-overlay.mp4            # nur Debug, niemals Trainingsinput
```

Episode-IDs sind eindeutige Verzeichnisnamen, Pilot-IDs `ep-<Seed mit mindestens 8 Ziffern>`. Alle Pfade im Manifest sind relativ. `episode.json` enthält `schema_version`, `episode_id`, `seed`, `config`, `config_sha256`, `simulator`, `asset_version`, `engine`, `samples`, `blender`, `projection`, `cameras`, `conditions`, `labels`, `videos`. `RASTER_PREVIEW` kennzeichnet ausschließlich den Blender-freien Funktionstest. C-L/R sind das Stereo-Startpaar; C-M ist erhöht. Kalibrierung enthält Zentrum und die Weltbasis `right`,`up`,`forward`, 3×3-Intrinsik, nominell keine Verzerrung, Pixelmaße, FPS und Global-Shutter-Annahme. `water_band_xyxy_px` benennt den optionalen Vollbildausschnitt für die ML-Crops (Standard 720p: `[0,317,1280,720]`). Fehlt das Feld bei älteren Daten, gilt das ganze Bild. Teachable-Machine protokolliert den tatsächlichen Bildausschnitt je Beispiel als `crop_xyxy_px`.

`labels.jsonl`: `frame` (nullbasiert), `timestamp_s=frame/fps`, `wave_regime`, `actors`. Akteur: `actor_id`, `label`, `motion_state`, `world_xyz_gt` (Kopfmittelpunkt, Meter), `orientation_xyz_rad`, `velocity_m_s`, `relative_velocity_m_s` (horizontal stromrelativ), `water_height_m`, `water_normal`, `head_water_offset_m`, `submerged_head_center`, `arm_angles`, `views`. Alle Weltwerte sind Simulator-GT, keine Stereo-/Kameraschätzung.

`views[C-L|C-M|C-R]`: `visible`, `visibility`, `bbox_xyxy_px`, `sample_counts`. Sichtbare Boxen stammen aus sichtbaren Oberflächenproben (Renderer: Mesh-Punkt + Raycast; Preview: Rastermaske), nicht aus ungeprüfter Vollkörperprojektion. `null` bedeutet keine verwendbare visuelle Box; `out_of_frame` bzw. `occluded_or_submerged` unterscheidet den Grund grob. Ursprung links oben, `x0,y0,x1,y1` in Pixelkantenkoordinaten; links/oben inklusiv, rechts/unten Grenze. Degradierte Streams speichern `bbox_scale=(sx,sy)`, Einstellungen und `source_sha256` des Originalstreams.

`manifest.json`: Episode-ID, Seed, Split, Bedingung, Konfigurationshash, Metadatendatei, Akteur-Klassenhäufigkeiten, Renderzeit und Bytes; außerdem Splitlisten und Verteilung. Keine Episode oder Seed darf in mehr als einem Split vorkommen. C-L/M/R und alle abgeleiteten Sensorvarianten bleiben zusammen. Test-Holdout: Wellenamplitude ≥0.5 m; zugleich andere Lichtparameter und Abstand. Diese Faktoren sind im Holdout gekoppelt, also keine identifizierbare Einzelursache. `low_variation` und `variable` werden zusätzlich getrennt als Trainingsauswahl angeboten.

## Optionales Medienprofil `water-frames`

`episode.json` setzt `media_profile: "water-frames"` und `videos: {}`. Primärdaten sind `frames/<Kamera>/<Frame:06d>.png` und `labels.jsonl`; `images[<Kamera>].sha256` enthält die Bild-Hashes in Frame-Reihenfolge. `labels_sha256` bindet die Labeldatei. Die Konfiguration beschreibt weiterhin den nominellen Sensor. `cameras[<Kamera>].render_box_xyxy_px` bezeichnet den geradzahlig ausgerichteten Ausschnitt im ursprünglichen Sensorbild. `size`, Intrinsik-Hauptpunkt und Boxen sind dagegen relativ zum gespeicherten Ausschnitt. Brennweite in Pixeln, Kamerapose und Zeitindizes bleiben unverändert. Die bei Bedarf erzeugte degradierte Bildvariante nutzt Skalierung, Rauschen, Unschärfe, Glanzlicht und Kontrast, aber keinen H.264-Kompressionsschritt.

`station_yolo.py --episode` schreibt `yolo.json` mit Referenz auf Bilder, Labels, Konfiguration, Kalibrierung, Modell-Hash und Inferenzparameter. `episode replay` und `build_station.py` erzeugen bei Bedarf MP4s separat. Das Training liest keine Replay-Proxys.

Der Validator prüft Metadaten, IDs, Koordinaten, Synchronität und Artefakt-Hashes. Mit `--decode` werden MP4-Streams außerdem vollständig dekodiert. Shards werden auf eine vorab feste Planliste verteilt; fertige Episoden werden beim Resume validiert. Parallel arbeitende Colab-Sessions verwenden getrennte lokale Ordner und führen Episoden erst vor dem abschließenden Manifestlauf zusammen. Ein unterbrochener Episodenrender wird vollständig neu erzeugt; unvollständige Staging-Pfade sind nicht als Episoden sichtbar.
