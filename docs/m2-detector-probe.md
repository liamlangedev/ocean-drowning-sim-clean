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
| 1280 | 384-px-Ausschnitte | 88 | 41 | 23 | 4 | 0 |
| 1280 | 256-px-Ausschnitte | 84 | 38 | 29 | 9 | 3 |

Mehr native Pixel helfen hier vor allem mit überlappenden Ausschnitten. Mehr IoU-Treffer allein reichen aber nicht: Keiner der Vollbildtreffer erreichte den Startscore einer Spur. Vier frische Beobachtungen in einer Kamera ergeben nur einen Schnitt mit der Wasser-Ebene, keine 3D-Ortung.

Mit 1280 px nativ und 256-px-Ausschnitten triangulierte die unveränderte Fusion **dieselbe Welt-ID** in Frame 8 aus zwei und in Frames 9–10 aus drei Kameras. Separater Vergleich mit den Simulatorreferenzen: Die Positionen liegen 0,134–0,145 m vom Kopfanker der wassertretenden Figur `a01` entfernt; für die drei anderen Figuren liegen die Abstände in diesen Frames jeweils über 3 m. Der Reprojektionsrest liegt bei 0,354–0,719 px. Nicht jede Trackbox erreicht die vorab festgelegte IoU-0,50-Grenze (0,327–0,568). Das ist ein positiver technischer Durchlauf auf **einem** Diagnoseclip, kein gehaltener Test und kein Beleg für robuste Mehrpersonen-Zuordnung, Genauigkeit in anderen Szenen oder reale Strände.

## Reproduktion

### Separate Ein-Schwimmer-Gegenprobe

Die auf dem Tower gerenderte Gegenprobe (12 Zeitpunkte × 3 Kameras, 1280 px nativ, 9 m Kameradistanz und ruhigere Wellen) hat die Ortung im Vollbild und mit 480-px-Ausschnitten **nicht** wiederholt. Im Vollbildlauf gab es 8 Detektionen, davon 1 Treffer bei IoU ≥ 0,50; mit 480-px-Ausschnitten waren es 6 Detektionen und ebenfalls 1 Treffer. Pro Variante erreichte nur eine Detektion den Startscore; keine bestätigte Spur und keine Triangulation. Die mediane Breite der sichtbaren Referenzbox war trotzdem rund 152 px. Größe allein erklärt die schwache Erkennung also nicht. Mit 256 px verlangt der höhere Wasserband-Ausschnitt (1280 × 504) 21 Fenster pro Bild, der ursprüngliche Clip (1280 × 402) nur 14. Die veröffentlichte CLI lehnt die Gegenprobe mit 21 Fenstern wie vorgesehen ab (Limit 16); das ist kein Detektorergebnis.

### Befehle

```bash
PYTHONPATH=src python scripts/export_runtime.py "$EPISODE" --output "$RUNTIME"
PYTHONPATH=src python scripts/assist_run.py "$RUNTIME" --weights "$YOLOX_ONNX" \
  --output "$RESULT" --tile-size 256
```

Für die Vollbild-Baseline `--tile-size` weglassen. Die CLI-Ausgaben für 640 px und 1280 px mit 256-px-Ausschnitten stimmen jeweils bytegenau mit der isolierten Probe überein. Lokale, nicht versionierte Nachweise: `outputs/quality-v4/m2-autonomous/` (`run-640.json`, `run-1280-cli-tile-256.json`, `ablation-640/`, `ablation-1280/`, `diagnosis-*/`).
