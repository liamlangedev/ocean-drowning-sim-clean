# V4-Renderabnahme

Synthetische Szenen; keine Aussage über reale Notfälle. Diese Prüfung ist kein Freigabeschein für Datenproduktion.

**Historische Referenz:** `outputs/quality-v4/reference/v3-center.png` (lokal, nicht versioniert), aus `outputs/station/media/ep-00000201/C-M.mp4` im alten Checkout bei 0,5 s. Ein vorhandenes Wasserband-Bild als Kontext, kein kontrollierter A/B-Vergleich. Für den kontrollierten Vergleich dieselbe Scene-v1-Konfiguration, Kameras und Zeitpunkte mit und ohne V4-Rezept rendern. Pro Änderung separat vermerken, ob nur Asset, Pose, Unterwasseroptik oder Material geändert wurde.

| Kriterium | Status | Datei / Frame | Prüfer | Kommentar |
|---|---|---|---|---|
| Menschliche Silhouette und Gelenkverformung | offen | — | — | Vollbild und Nahansicht prüfen |
| Haut und Kleidung wirken nicht wie glänzende Ellipsoide | bestanden | M1-Abnahmekandidat, Figurenoptik im Nahvergleich | Nutzer | Teilfreigabe nur für Haut und Schwimmbekleidung; Rezeptfingerprint siehe unten |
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

## Zweite Probe: V4 Coastal (nicht freigegeben)

Weiterverwendet werden das geprüfte MPFB-Basismesh, das `game_engine`-Rig, Wassergeometrie und Blender-Materialknoten. `scripts/author_coastal_motion.py` übersetzt Körperraum-Richtungen mit Blenders `mathutils` in lokale Keyframes; kein weiteres Asset, Add-on, Konto oder MoCap-Datensatz ist nötig. Die Bewegungen sind synthetisch, keine validierten Notfallmuster. Der alte Kraulzyklus scheitert im Rig-Test an der Vorwärtsstreckung. Im neuen Zyklus strecken sich beide Hände um eine halbe Periode versetzt vor den Kopf. Die passive Pose bleibt im Körperraum ruhiger. Das neue Rezept erzeugt kleine, rein visuelle Schaumpatches nur an bewegten Händen nahe der lokalen Wellenoberfläche; es nutzt weder Klassenlabels noch die früheren V3-Armwinkel. Dies ist keine Flüssigkeitssimulation. `foam_enabled` schaltet sowohl die Personeneffekte als auch den Whitecap-Beitrag des Meer-Shaders ab; Geometrie, Wellen und sonstige Shader-Eigenschaften bleiben unverändert.

**Kontrollierte Probe:** `baseline-4sp` und `coastal-4sp` unter `outputs/quality-v4/`; derselbe Seed, identische Kamera- und Zeitindizes, unveränderte Welttrajektorien, dasselbe Mesh, 12 × 3 Bilder bei 640 × 202, Cycles/CPU mit vier Samples. Laufzeiten: 179,071 s und 215,915 s; die Läufe überschnitten sich zeitweise, daher kein Geschwindigkeitsvergleich. `coastal-review/C-M-comparison.mp4` zeigt links die Kontrolle, rechts die neue Probe. `matched-crops.png` zeigt in beiden Varianten exakt denselben Bildausschnitt pro Person/Kamera bei Frame 6; die Vergrößerung erhöht nicht die Auflösung. Die Änderung bündelt Pose und Kontakt-Gischt und isoliert nicht deren jeweilige Bildwirkung.

**Abnahmebefund:** Vorwärtsstreckung, Seitenwechsel, Ruhe der passiven Pose und Kopfanker wurden am realen Rig technisch geprüft. Plausibilität im Wasser bleibt zur Sichtprüfung offen. Bei der kleinen Auflösung bleiben stehende Köpfe im Median etwa 7–9 Pixel breit. Die passive Figur hat nun weniger Ansichten mit sichtbarer Referenzbox (24 statt 36 von 36). Der gematchte YOLOX-Smoke ergab 23 → 15 Detektionen, jeweils 0 bestätigte Trackbeobachtungen und 0 Triangulationen. Das ist keine Verbesserung der Detektierbarkeit und kein Grund, die Vorschau als Trainingsdaten freizugeben.

```bash
# Alte und neue Vorschau sind getrennte Rezepte; den vorherigen Vergleich nicht überschreiben.
OCEAN_BLENDER_THREADS=4 uv run --no-sync python scripts/render_quality.py \
  outputs/quality-v4/coastal-trial --blender "$BLENDER" \
  --recipe configs/render_v4_coastal.json --samples 4 --timeout-s 350 \
  --control outputs/quality-v4/baseline-4sp

# Optional: lokale Bewegungsbibliothek in ein neues Verzeichnis nachbauen.
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python scripts/author_coastal_motion.py -- \
  --asset outputs/assets/human-v4/human.blend --output outputs/quality-v4/rebaked-motions
```

## M1-Abnahmekandidat: UV-Haut und separate Schwimmbekleidung

`configs/render_v4_review.json` verwendet dasselbe MPFB-Basismesh, Rig und dieselben Coastal-Bewegungsdaten, aber ein neues Asset mit gepackten UV-Masken für Gesicht, Lider und Lippen. Die drei Dateien stammen aus dem bereits lokal geprüften, gepinnten [MPFB-Quellstand](https://github.com/makehumancommunity/mpfb2/tree/d0a32e57a7f915cb2f2b95410e2117648c7bbb7e/src/mpfb/data/textures); die [Upstream-Assetlizenz](https://github.com/makehumancommunity/mpfb2/blob/d0a32e57a7f915cb2f2b95410e2117648c7bbb7e/LICENSE.md#c-the-license-for-the-bundled-assets) umfasst diese gebündelten Texturen (CC0 1.0). `provenance.json` hält ihre Einzelhashes fest. Das sind Bereichsmasken, keine Fotoscans. Für die Badekleidung wird ein separates Teilmesh aus dem Körper abgeleitet, mit übernommenen Rig-Gewichten, Stoffdicke und eingefasstem Rand. Kein Stoffsolver, kein externes Kleidungsasset. Haut und Kleidungsfarben bleiben unabhängig von der Szenarioklasse.

```bash
BLENDER_USER_RESOURCES="$PWD/.tools/blender-m1-look" \
XDG_CONFIG_HOME="$PWD/.tools/blender-m1-look-config" \
"$BLENDER" -b --factory-startup --disable-autoexec --python-exit-code 1 \
  --python scripts/prepare_human_asset.py -- --mpfb .tools/mpfb2 \
  --output outputs/assets/human-v4-look --project-root "$PWD" --skin-masks
OCEAN_BLENDER_THREADS=4 uv run --no-sync python scripts/render_quality.py \
  outputs/quality-v4/m1-water-trial --blender "$BLENDER" \
  --recipe configs/render_v4_review.json --samples 4 --timeout-s 350 \
  --control outputs/quality-v4/coastal-4sp
```

Die native Präsentations-Nahaufnahme nutzt `--closeup C-M:300,260,400,320:4` im bestehenden Blender-Renderer. Derselbe Ausschnitt ist pro Variante vierfach dichter gerendert (400 × 240), nicht aus dem kleinen Original hochskaliert. Der geprüfte Vergleich `outputs/quality-v4/m1-native-closeups/comparison.mp4` enthält 12 Frames bei 8 FPS, links Coastal und rechts UV/Hautbekleidung; identische Kameras, Bewegung und Cycles-Einstellungen. Standbilder der Frames 0, 3 und 6 liegen daneben. Die Präsentations-Nahaufnahme hat keine Runtime-Kalibrierung für ihren Ausschnitt und darf weder als Runtime- noch als Trainingspaket verwendet werden.

Die reguläre Dreikamera-Episode ist davon getrennt. Der erste CPU-Versuch erreichte parallel zur Nahaufnahme das 350-s-Limit und veröffentlichte kein Teilresultat. Der einzelne Wiederholungslauf (`outputs/quality-v4/m1-water-review/episode`) war nach 181,877 s fertig: 12 Frames × 3 Kameras, vollständig dekodiert und validiert. Szene, Kameras, Zeitpunkte, Trajektorien, Bewegungsdateien und Renderparameter stimmen mit `coastal-4sp` überein. `m1-water-review/review/C-M-comparison.mp4` zeigt links Coastal, rechts den Kandidaten. Der Rezeptfingerprint `5ca7389f2e8c11f05f995a65126ae4245d8f472ff8291a4666e42bc343657f56` stimmt mit der Nahprobe überein. Das Opt-in-Blender-Asset-/Kleidungsprüfprogramm und die 134 Tests der isolierten Staging-Fassung bestanden.

**Teilfreigabe zur Figurenoptik:** Der Nutzer hat Haut und Schwimmbekleidung des aktuellen Kandidaten bestätigt: „ja die figurenoptik ist gut“. Referenz: `outputs/quality-v4/m1-native-closeups/comparison.mp4`, rechte Seite. Die Freigabe gilt für den oben genannten Rezeptfingerprint (bindet Asset und Bewegungsdateien), Asset-SHA-256 `57689c1700edb4181972c5cdb09a6145f555bca58496da31dd392f78d5264cea`. Sie ist keine Gesamtfreigabe des Rezepts; `quality_approved` bleibt `false`.

**Technischer Befund für M1.12:** Synchronität und Kamerakonsistenz verifiziert. Die maximale Projektionsabweichung im Projektionscheck beträgt 0,000112 px; die Bildboxen selbst bleiben eine Stichprobenschätzung. Die beiden aufrechten Figuren belegen im Median rund 7–9 px sichtbare Breite. Damit ist der Detailgewinn der Nahaufnahme kein Nachweis für informative Runtime-Crops. Silhouette und Gelenkverformung, Wasserkontakt und Bewegungswirkung bleiben gesondert zu prüfen. Keine Freigabe für Datenproduktion oder Training.

## Optionale Kaggle-GPU-Qualitätsprobe

Für eine lokale Paketprüfung ein bereits in Blender geprüftes `.blend` und dessen Einzel-Registry in einem separaten Verzeichnis bereitstellen. Der Asset-Pfad in dieser Kopie der Registry ist relativ zum Bundle (z. B. `human.blend`); ID, Herkunft, Lizenz und SHA-256 bleiben unverändert. `REV` muss den Runner und das unveränderte Rezept enthalten.

```bash
uv run --no-sync python scripts/kaggle_push.py --stage quality \
  --ref "$REV" --user "$KAGGLE_USER" --slug "$PREVIEW_SLUG" \
  --recipe configs/render_v4_review.json --asset-bundle "$BUNDLE" \
  --frames 2 --samples 4 --width 640 --prepare "$NEW_DIR"
```

`--prepare` erzeugt nur lokale Kerneldateien. Für eine gesondert autorisierte Einreichung wird stattdessen `--asset-dataset <user>/<slug>` benötigt. Der Launcher liest vor der Einreichung die Sichtbarkeit, den Eigentümer und den Slug von Kaggle zurück. Öffentliche, nicht eindeutig private, falsche oder nicht prüfbare Datasets blockieren den Start. Das Dataset muss das gepinnte Bundle enthalten; der Runner prüft dessen Hash vor dem Render. Die Probe rendert höchstens eine Episode mit 12 Frames und 8 Samples und akzeptiert nur OptiX oder CUDA. Ein erfolgreicher Offline-Check ist weder ein GPU-Lauf noch ein Geschwindigkeitsnachweis.
