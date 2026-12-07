# M2/M3: Sieben Review-Szenen gegen Simulatorreferenzen

## Aufbau

- Sieben unabhängige Szenen aus `review-set-v1`, je 16 Zeitpunkte × 3 kalibrierte Kameras, 640–1280 px nativ, vier Samples. Gerendert auf dem Tower, lokal vollständig dekodiert und geprüft.
- Inferenz läuft ausschließlich auf exportierten Runtime-Paketen (`scripts/export_runtime.py`), ohne `labels.jsonl`. Erst die Auswertung liest die Referenzen: `scripts/review_score.py`.
- Zuordnung gierig nach Score bei IoU ≥ 0,30. IoU 0,50 wird zusätzlich berichtet, ist hier aber kein sinnvolles Hauptmaß: Die Referenzboxen sind Oberflächenstichproben der sichtbaren Haut/Wasserlinie (median 7–17 px hoch), Detektorboxen umfassen die ganze sichtbare Figur samt Gischt. Ein korrekter Treffer erreicht deshalb oft nur IoU 0,3–0,5.
- Detektorschwelle 0,10, Treffer zum Spurstart ab 0,50. Tracker, Fusion und Triangulation unverändert. Jede Zeile zählt Beobachtungen über die Zeit, nicht verschiedene Personen.

## Ergebnis, 256-px-Ausschnitte

| Szene | Akteure | Breite | Recall IoU 0,3 | Ab 0,50 Score | Weltpositionen | davon trianguliert | Median-Fehler (tri.) | P90-Fehler |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| treading-calm | 1 tretend | 640 | 0,81 | 0,27 | 5 | 0 | 0,268 m (–) | 0,283 m |
| mixed-high-res | 3 gemischt | 1280 | 0,75 | 0,34 | 21 | 16 | 0,281 m (0,169) | 0,725 m |
| irregular-motion | 2 gemischt | 640 | 0,60 | 0,17 | 18 | 8 | 0,087 m (0,056) | 0,278 m |
| mixed-pair | 2 gemischt | 960 | 0,55 | 0,23 | 3 | 3 | 0,096 m (0,096) | 0,096 m |
| mixed-rough-water | 4 gemischt | 640 | 0,29 | 0,10 | 6 | 2 | 0,752 m (0,395) | 0,979 m |
| floating-and-swimmer | 2 (1 passiv) | 640 | 0,03 | 0,00 | 0 | 0 | – | – |
| swimming-varied | 1 schwimmend | 640 | 0,00 | 0,00 | 0 | 0 | – | – |

Ausschnittgröße: 256 px ist in jeder Szene mit Signal die beste Wahl; 384 und 480 px verlieren durchgängig Recall und liefern nur noch in vier bzw. drei Szenen überhaupt Weltpositionen. Auch der Ortungsfehler wächst mit größeren Ausschnitten (mixed-high-res: 0,28 m bei 256, 0,31 m bei 384, 0,64 m bei 480). In der zweiten Serie wurde 384 px für sechs Szenen gegengeprüft: in keiner besser (fünf schlechter, eine gleich). Zahlen für alle drei Größen stehen in `score.json` je Szene.

## Was daraus folgt

**Ortung funktioniert, wo die Figur sichtbar groß ist.** Sobald Detektionen und Kameraüberschneidung vorhanden sind, liegt der Median-Fehler der triangulierten Positionen bei 0,087–0,281 m gegenüber dem Kopfanker der Referenz. In `mixed-high-res` sind 16 von 21 Weltpositionen echte Mehrkammer-Schnitte.

**Schwimmer unter der Oberfläche fallen vollständig aus.** `swimming-varied` liefert bei allen drei Ausschnittgrößen null Detektionen, `floating-and-swimmer` praktisch null. Die sichtbare Referenzhöhe beträgt dort 8 px bzw. 10 px. Eine Gegenprobe mit 8-facher Hochskalierung des Kopfbereichs (Ausschnitt 64 px, LANCZOS) ergibt in 2 von 3 geprüften Frames genau eine Detektion mit Score 0,20 — unter der Spurstartschwelle. Das ist keine Frage von Ausschnittgröße oder Schwellwert: Ein 8 px hoher Umriss aus Kopf und Arm ist für ein COCO-Personenmodell keine erkennbare Person.

**Rauere Wellen kosten Recall.** `mixed-rough-water` (Amplitude 0,35) sinkt trotz vier Akteuren auf 0,29 Recall; zwei der wenigen Ortungen liegen über 0,7 m daneben. Gischt und Wasserlinie erzeugen dort zusätzliche Boxen.

**Das ist kein Nachweis für reale Strände.** Alles hier ist synthetisch, die Referenzen sind Stichproben und die Spurstartschwelle ist unkalibriert. Die Aussage reicht bis „innerhalb dieser Renderverteilung".

## Konsequenz für die Szenenparameter

Die Detektionsgrenze liegt bei etwa 20 px sichtbarer Silhouettenhöhe. Bei 640 px Breite, 14 m Kameradistanz und ROI 8 × 6 m ergibt das für Schwimmer nur 8 px. Die laufende zweite Review-Serie (`review-set-v2`) prüft deshalb dieselben Bewegungsklassen bei ROI 3 × 2,5 m und 11–18 m Kameradistanz, also bei etwa vierfacher Abbildungsgröße. Erst deren Auswertung entscheidet, ob die Lücke über die Renderparameter schließbar ist oder das Modell selbst das Problem ist.

## Reproduktion

```bash
PYTHONPATH=src python scripts/export_runtime.py "$EPISODE" --output "$RUNTIME"
PYTHONPATH=src python scripts/assist_run.py "$RUNTIME" --weights "$YOLOX_ONNX" \
  --output "$RESULT" --tile-size 256
PYTHONPATH=src python scripts/review_score.py "$EPISODE" "$RESULT" --output "$SCORE"
```

Die Auswertung ist reine Nachverarbeitung gespeicherter Läufe; sie braucht weder GPU noch Blender und liest die Referenzen erst nach der Inferenz. Lokale, nicht versionierte Nachweise: `outputs/quality-v4/m2-autonomous/review-set-v1/`, `review-inference-v2/`, `review-set-v2/`, `review-v2-inference/`.

## Messreihe: hilft Nähe? (`envelope-c1`)

Ein Schwimmer, **eine** Kamera (`camera.names: ["C-M"]`), sonst gleiche Szene, nur `camera.roi` verändert. Fünf Szenen, je 16 Zeitpunkte, 640 px, Ausschnitte 256 px.

| ROI | sichtbare Silhouette | Detektionen | davon ≥ 0,50 | bester Score | Recall IoU 0,3 | Weltpositionen |
|---|---:|---:|---:|---:|---:|---:|
| 1,5 m | 37,1 × 8,0 px | 4 | 0 | 0,393 | 0,250 | 0 |
| 2,0 m | 36,6 × 8,1 px | 2 | 0 | 0,361 | 0,125 | 0 |
| 3,0 m | 37,9 × 7,9 px | 3 | 0 | 0,224 | 0,125 | 0 |
| 4,0 m | 38,1 × 7,8 px | 4 | 0 | 0,394 | 0,188 | 0 |
| 6,0 m | 36,8 × 7,8 px | 1 | 0 | 0,307 | 0,062 | 0 |

Die sichtbare **Höhe bleibt bei etwa 8 px**, egal wie klein das ROI wird; nur die Breite des Kopfstreifens liegt konstant bei etwa 37 px. Ein kraulender Schwimmer zeigt im Wasser nur den Kopf; die Abbildungsgröße ändert sich dadurch nicht, und die Detektion bleibt bei Score 0,22–0,39 — unter der Spurstartschwelle von 0,50. Näher rendern ist damit **keine** Lösung.

Daraus folgen drei Optionen, und keine ist eine Code-Reparatur:

1. **Als Grenze akzeptieren.** Bewertet werden Zustände mit sichtbarem Oberkörper (tretend, aktiv, passiv): Recall 0,49–0,75, triangulierte Positionen 0,08–0,28 m Median.
2. **Eigenen Detektor auf dieser Domäne trainieren.** Setzt validiertes, privates Dataset und einen Trainingslauf voraus.
3. **Kamerageometrie ändern** (steiler von oben), damit mehr Körper über der Wasserlinie liegt. Kostet neue Kalibrierung und Renderrunde.

Bis zu einer Entscheidung bleibt der Stand: M2/M3 funktionieren für sichtbare Figuren, nicht für kraulende Schwimmer unter der Oberfläche.

