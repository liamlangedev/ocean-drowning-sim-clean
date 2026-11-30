# Manueller Teachable-Machine-Schritt

**Ziel:** Vier synthetische Bildklassen als Vergleich zum zeitlichen Videomodell. Teachable Machine sieht einzelne Bilder und keine Bewegungsverläufe. Ein Modell aus diesem Material darf nicht zur Bewertung echter Personen oder zur Auslösung von Alarmen verwendet werden.

## Datensatz vorbereiten

```bash
uv run --no-sync python -m ocean_sim.teachable prepare outputs/pilot/dataset \
  --output outputs/teachable-machine --samples 12
```

`outputs/teachable-machine/` enthält `train/`, `val/`, `test/`, jeweils mit den vier Klassenordnern, `TRAIN-ONLY.zip`, `contact-sheet.jpg`, `examples.json` sowie CSV-Vorlagen für die manuelle Auswertung. **Nur `train/` hochladen.** Verwende bei einer Vorschau `outputs/pilot-preview` und einen separaten Ausgabeordner; Raster-Vorschaubilder sind nicht die Blender-Daten. Pilotbeispiele eignen sich als Bedienprobe, nicht als belastbarer Modellvergleich.

## Automatische Variante (vorläufig)

```bash
uv run --no-sync python -m ocean_sim.auto_teachable outputs/pilot/teachable-machine --output outputs/auto-teachable
```

Eingefrorener DINOv2-small-Backbone (Apache-2.0) mit TM-Kopf (Dense 100 → Softmax). Schreibt `val-/test-predictions.csv` im Format unten und `results.json` mit Auswertung. Der manuelle Browserlauf ersetzt das später; beide lassen sich mit `teachable evaluate` vergleichen.

## Training im Browser

1. [Teachable Machine](https://teachablemachine.withgoogle.com/train) → **Image Project** → **Standard image model** öffnen.
2. Vier Klassen anlegen, exakt in dieser Reihenfolge: `swimming`, `treading_safe`, `active_drowning`, `passive_drowning`.
3. Für jede Klasse die Bilder nur aus dem entsprechenden `train/<klasse>/`-Ordner über **Upload** auswählen (ZIP bei Bedarf vorher entpacken). Kontrolliere die Klassenanzahl mit `examples.json`. Keine `val/`- oder `test/`-Bilder in irgendeine Trainingsklasse ziehen.
4. **Train Model** wählen. Hyperparameter (Epochen, Batchgröße, Lernrate), Datum und `dataset_manifest_sha256` notieren. Die interne Stichprobe von Teachable Machine ist kein gültiger Ersatz für unseren Episoden-Holdout.
5. In der Vorschau den Eingabemodus **File** wählen und `val/`-Bilder einzeln prüfen. Pro Bild die am höchsten bewertete Klasse in `val-predictions-template.csv` eintragen. Erst nach Festlegen aller Einstellungen mit `test/` wiederholen; keine Auswahl nach Test-Ergebnis.
6. **Export Model → TensorFlow.js → Download my model**. Modell, Metadaten und Gewichtsdateien zusammen unter einem ignorierten `outputs/`-Pfad ablegen. Kein Upload auf einen öffentlichen Hosting-Link nötig. Notiere reale Exportdateien und Browser-Version. Dieser Export wird nicht automatisch als Video-Modell geladen.

## Auswerten

```bash
uv run --no-sync python -m ocean_sim.teachable evaluate outputs/teachable-machine \
  outputs/teachable-machine/val-predictions-template.csv --split val --output outputs/tm-val.json
uv run --no-sync python -m ocean_sim.teachable evaluate outputs/teachable-machine \
  outputs/teachable-machine/test-predictions-template.csv --split test --output outputs/tm-test.json
```

Die CSV muss alle Beispiele des gewählten Splits genau einmal enthalten. Der Bericht enthält Confusion Matrix, Macro-F1, Klassen-Recall und Ergebnisse nach Bedingungen. Ein hoch bewertetes Bild ist **kein Nachweis einer Notlage**. Die passiven/aktiven Zustände, Okklusion und sichtbare Zielgrößen stammen ausschließlich aus der Simulation. Die Exportanleitung ersetzt keinen tatsächlich ausgeführten Browser-Trainingslauf.
