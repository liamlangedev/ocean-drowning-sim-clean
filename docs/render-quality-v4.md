# V4-Renderabnahme

Synthetische Szenen; keine Aussage über reale Notfälle. Diese Prüfung ist kein Freigabeschein für Datenproduktion.

**Historische Referenz:** `outputs/quality-v4/reference/v3-center.png` (lokal, nicht versioniert), aus `outputs/station/media/ep-00000201/C-M.mp4` im alten Checkout bei 0,5 s. Ein vorhandenes Wasserband-Bild als Kontext, kein kontrollierter A/B-Vergleich. Für den kontrollierten Vergleich dieselbe Scene-v1-Konfiguration, Kameras und Zeitpunkte mit und ohne V4-Rezept rendern. Pro Änderung separat vermerken, ob nur Asset, Pose, Unterwasseroptik oder Material geändert wurde.

| Kriterium | Status | Datei / Frame | Prüfer | Kommentar |
|---|---|---|---|---|
| Menschliche Silhouette und Gelenkverformung | offen | — | — | Vollbild und Nahansicht prüfen |
| Haut und Kleidung wirken nicht wie glänzende Ellipsoide | offen | — | — | Materialien separat vergleichen |
| Wasserlinie und Verdeckung stimmen mit Haltung überein | offen | — | — | Derselbe Zeitpunkt in allen Ansichten |
| Bewegung lesbar; kein Armflattern und keine starre T-Pose | offen | — | — | Tatsächlichen Clip ansehen |
| Personen und Posen bleiben kameraübergreifend konsistent | offen | — | — | Zeitindizes und Kameramatrizen vergleichen |
| Modell-Crops zeigen relevante Person und Wasserkontext | offen | — | — | Original und Crops nebeneinander |
| Deformierte Geometrie und Referenzlabels stimmen überein | offen | — | — | Sichtbare Stichproben von projizierter Körperausdehnung unterscheiden |

Zulässige Werte: `offen`, `bestanden`, `abgelehnt`. Eine Projektionsprüfung oder ein Detektortreffer ersetzt keine visuelle Freigabe. Der technische Referenzpunkt ist die Mitte des Kopf-Bones, nicht die Fußposition; er ist keine Garantie, dass der Kopf sichtbar ist. Sichtbarkeitsboxen sind Schätzungen aus Oberflächenstichproben, keine exakten Pixelmasken.

## Provenienz des lokalen Basisassets

MPFB 2.0.18, [geprüfter Quellstand](https://github.com/makehumancommunity/mpfb2/tree/d0a32e57a7f915cb2f2b95410e2117648c7bbb7e), [Lizenztrennung](https://github.com/makehumancommunity/mpfb2/blob/d0a32e57a7f915cb2f2b95410e2117648c7bbb7e/LICENSE.md): Add-on GPL-3.0-or-later, mitgelieferte Basisassets CC0-1.0. Das lokale Asset verwendet nur Basis-Mesh und `game_engine`-Rig, keine Dritttexturen. `outputs/assets/human-v4/{provenance,inspection}.json` hält die tatsächlich geprüfte Blender-Version, Lizenzdatei-Hashes, Mesh-/Rig-Daten und die Prüfsumme der `.blend` fest. Erneuter Export kann eine andere `.blend`-Prüfsumme liefern; die Registry muss das tatsächlich geprüfte Artefakt referenzieren.

## Abnahme und Grenzen

Die kontrollierte lokale Probe verwendet auf V3 und V4 dieselbe Scene-v1-Konfiguration und Kalibrierung: 12 Frames bei 8 FPS, 640×360 vor Wasserband-Crop, Cycles/CPU, zwei Samples. `outputs/quality-v4/review/` enthält `comparison.png`, `reference-crops.png` und `C-{L,M,R}.mp4` (je 12 Frames, 640×202). Die Crops stammen aus Simulator-Referenzboxen und sind **keine** validierten Detektorcrops. Die optische Freigabe steht aus. Der echte YOLOX-Smoke ergab 15 Detektionen, keine frisch bestätigten Tracks und damit keine Triangulation.

```bash
# Lokale, geprüfte Kopie des gepinnten MPFB-Quellstands und Blender 4.5.3 vorausgesetzt.
BLENDER_USER_RESOURCES="$PWD/.tools/blender-v4-profile" \
XDG_CONFIG_HOME="$PWD/.tools/blender-v4-config" \
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python scripts/prepare_human_asset.py -- --mpfb .tools/mpfb2 \
  --output outputs/assets/human-v4 --project-root "$PWD"
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python scripts/inspect_human_asset.py -- --asset outputs/assets/human-v4/human.blend \
  --output outputs/assets/human-v4/inspection.json
OCEAN_BLENDER_THREADS=4 uv run --no-sync python scripts/render_quality.py \
  outputs/quality-v4/trial --blender "$BLENDER"
```

Kontaktbogen, kurzer Clip und Personencrops zur Freigabe vorlegen. Freigabe an Rezept-, Asset- und Motion-Hashes binden. Änderungen machen die Freigabe ungültig. Bis dahin keine Dataset-Großproduktion und kein Training.
