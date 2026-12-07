# M2/M3: Detektorprobe auf synthetischen Kamerabildern

## Aufbau

- V4-Review-Rezept `configs/render_v4_review.json`, Seed 11, 12 Zeitpunkte, drei kalibrierte Kameras, Cycles mit vier Samples. Die native 1280-px-Folge wurde auf dem Tower gerendert und vollständig dekodiert. Gegen die vorhandene 640-px-Folge stimmen Szene, Zeitpunkte, Akteursdaten ohne Bildprojektion und Rezept-/Asset-/Motion-Hashes überein.
- YOLOX-S aus dem gepinnten ONNX-Adapter, Detektorschwelle 0,10, Treffer zum Start einer Spur ab 0,50. Tracker und Triangulation unverändert. Bei Ausschnittmodus: bildfeste Rasterfenster mit Überlappung, Rücktransformation in originale Bildkoordinaten und Unterdrückung überlappender Duplikate. Keine Simulatorpositionen oder Referenzboxen im Runtime-Paket.
- Erst nach der Inferenz wurden die eingefrorenen Boxen gegen die separaten Simulatorreferenzen ausgewertet, nach Score und eindeutig bei IoU ≥ 0,50. Die Referenzen sind Oberflächenstichproben, keine exakten Pixelmasken. Die Tabelle zählt Beobachtungen über die Zeit, nicht verschiedene Menschen.

| Native Breite | Detektor-Eingabe | Detektionen | IoU-50-Treffer (von 126 Referenzen) | Ab 0,50 Score | Frische bestätigte Spurbeobachtungen | Triangulationen |
|---:|---|---:|---:|---:|---:|---:|
| 640 | Vollbild | 14 | 2 | 0 | 0 | 0 |
| 640 | 320-px-Ausschnitte | 45 | 15 | 8 | 0 | 0 |
| 640 | 256-px-Ausschnitte | 56 | 19 | 16 | 4 | 0 |
| 1280 | Vollbild | 37 | 6 | 0 | 0 | 0 |
| 1280 | 640-px-Ausschnitte | 68 | 38 | 3 | 0 | 0 |
| 1280 | 480-px-Ausschnitte | 71 | 35 | 17 | 4 | 0 |

Mehr native Pixel helfen hier vor allem mit überlappenden Ausschnitten. Mehr IoU-Treffer allein reichen aber nicht: Keiner der Vollbildtreffer erreichte den Startscore einer Spur. Vier frische Beobachtungen in einer Kamera ergeben nur einen Schnitt mit der Wasser-Ebene, keine 3D-Ortung. Die Mehrkamera-Abnahme bleibt offen. Der Clip ist ein Diagnosefall, kein gehaltenes Testset und kein Nachweis für reale Strände.

## Reproduktion

```bash
PYTHONPATH=src python scripts/export_runtime.py "$EPISODE" --output "$RUNTIME"
PYTHONPATH=src python scripts/assist_run.py "$RUNTIME" --weights "$YOLOX_ONNX" \
  --output "$RESULT" --tile-size 256
```

Für die Vollbild-Baseline `--tile-size` weglassen. Die 640-px-CLI-Ausgabe mit 256-px-Ausschnitten stimmte bytegenau mit der isolierten Probe überein. Lokale, nicht versionierte Nachweise: `outputs/quality-v4/m2-autonomous/` (`run-640.json`, `ablation-640/`, `ablation-1280/`, `diagnosis-*/`).
