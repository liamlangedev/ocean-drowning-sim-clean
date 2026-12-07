# Abschluss-Zwischenstand

Dieses Dokument beschreibt den Stand, mit dem das Projekt vorerst abgeschlossen wird: was geprüft ist, welche Grenzen gemessen sind, was fehlt und was bewusst nicht angefasst wurde. Alle Zahlen stammen aus synthetischen Szenen; es gibt keine Aussage über reale Strände.

## Was das System tut

Synthetische Szenen erzeugen → YOLOX-Personendetektion pro Kamera → Spur pro Kamera → Zuordnung derselben Person über Kameras → Position (Triangulation aus mindestens zwei Blickwinkeln, sonst Rückprojektion auf die Wasser-Ebene) → zeitlicher Zustand → Hinweis mit Bildbeleg für den Menschen. Die Kette ist als Runtime-Paket ohne Ground Truth exportierbar; die Auswertung liest die Referenzen erst nach der Inferenz.

## Geprüft und belegt

**Szenen und Renderqualität.** Sieben Szenen der ersten Review-Serie und 16 der zweiten sind auf dem Tower gerendert, vollständig dekodiert und validiert (110–325 s je Szene, drei Kameras). Die Figurenoptik ist freigegeben; Bewegungswirkung und Wasserkontakt sind gerendert, aber nicht abgenommen.

**Detektion und Ortung.** Auswertung gegen Simulatorreferenzen, 256-px-Ausschnitte, Detektorschwelle 0,10, Zuordnung bei IoU 0,3 ([vollständige Tabellen](m2-review-scenes.md), [Galerie](../outputs/quality-v4/m2-autonomous/review-gallery/index.html)):

| Kennzahl | Wert |
|---|---|
| Szenen ausgewertet | 31 (7 + 16 + 5 ROI-Reihe + 3 Kamerahöhe) |
| Median-Recall über die 23 Szenen der beiden Review-Serien | 40 % |
| Szenen mit ≥ 30 % Recall | 15 von 23 |
| Weltpositionen über alle 31 Szenen | 137, davon 59 trianguliert |
| Median-Fehler trianguliert | 0,028–0,166 m in den fünf besten Szenen; schlechtester 0,754 m |
| Bester Einzelwert | 100 % Recall, 34 Positionen, 13 trianguliert, 0,11 m (eine Figur, ruhiges Wasser) |

**Ausschnittgröße.** 256 px ist in jeder Szene mit Signal die beste Wahl; 384 und 480 px verlieren Recall und liefern weniger Weltpositionen.

**Ein-Kamera-Betrieb.** Szenen können ihre Kameras deklarieren (`camera.names`). Ein-Kamera-Renderings kosten etwa ein Drittel: 36–80 s statt 110–325 s. Verifiziert bis zur Inferenz auf dem exportierten Paket.

## Gemessene Grenzen

**Kraulende Schwimmer sind nicht detektierbar.** Sichtbar ist ein etwa 8 px hoher Kopfstreifen. Zwei Messreihen schließen die naheliegenden Auswege aus:

- ROI 1,5–6,0 m: Höhe bleibt 8 px, bester Score 0,39, keine bestätigte Spur ([Tabelle](m2-review-scenes.md#messreihe-hilft-nähe-envelope-c1)).
- Kamerahöhe 3,2 → 8,0 m: Silhouette wächst auf 19 px, Erkennung wird aber schlechter (bester Score 0,18 → 0,11), weil ein Schwimmer von oben durch die Wasseroberfläche für ein COCO-Modell weniger nach Mensch aussieht.

Damit bleibt als einziger Weg ein auf dieser Domäne trainierter Detektor — oder die dokumentierte Grenze.

**Detektion ohne Spurstart.** In mehreren Szenen gibt es Detektionen, aber keine Weltposition: 8–9 Treffer über 0,50 verteilt auf 16 Zeitpunkte × 3 Kameras reichen nicht für aufeinanderfolgende Treffer pro Kamera. Ab etwa 25–35 Treffern über 0,50 entstehen Spuren (Beispiel: `three-close` 35 → 22 Positionen).

**Licht und Wasser.** Gegenlicht kostet fast alles (Recall 0,06), raues Wasser ebenfalls (0,29 bei vier Figuren). Das sind Szenenparameter, keine Modellfehler.

## Was fehlt und blockiert ist

- **M4 (Klassifikator-Vergleich A/B):** kein Teachable-Machine-Export und kein ladbarer ViViT-Checkpoint im Bestand. Ohne diese Dateien nicht abhakbar.
- **Kaggle-Dataset:** Privatheit nicht belegt, deshalb kein Training und keine Submission.
- **M5-Bedienabnahme:** Orchestrator, TM-Brücke und Web-Oberfläche sind vorhanden und per HTTP getestet; ein echter Browser-Durchlauf mit echtem TM-Lauf fehlt.
- **Visuelle Abnahmen:** Bewegungswirkung und Wasserkontakt der Figuren sind offen (M1.8/M1.12).

## Reproduktion

```bash
# Auswertung eines gespeicherten Laufs
PYTHONPATH=src python scripts/review_score.py "$EPISODE" "$RESULT" --output "$SCORE"

# Galerie aus allen score.json neu bauen
PYTHONPATH=src python scripts/build_review_gallery.py \
  --root outputs/quality-v4/m2-autonomous \
  --output outputs/quality-v4/m2-autonomous/review-gallery

# Tests
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p 'test_*.py'
```

Die Galerie ist statisch und ohne Server nutzbar (`file://…/review-gallery/index.html`). Sie zeigt pro Szene einen Ausschnitt mit Referenz- und Detektionsboxen, alle Kennzahlen und die beiden Messreihen.
