# Kamera- und Triangulationssetup

## Entscheidung in Kuerze

Fuer den ersten Prototyp wird ein **kompaktes Dreikamera-Cluster mit etwa 2.4 m horizontaler Basisbreite** modelliert: zwei seitliche Kameras als primaeres Stereo-Paar, eine mittlere/leicht erhoehte Kamera fuer zusaetzliche Sicht und Ausfallsicherheit. Die gemeinsame ROI liegt im mittleren Bereich der Kamerasichtfelder. Kameras stehen auf einem starren, vermessenen Rahmen bzw. drei fest verankerten Positionen; die ganze Anordnung passt in eine ungefaehre Grundflaeche von **2.5 m x 1.0 m** und ist weder ein winziger Webcam-Aufbau noch eine kilometerweit getrennte Kuesten-Stereobasis.

Das ist ein guter **mittlerer Labormassstab fuer Simulation und kontrollierte Tests**, aber nicht automatisch ein geeignetes echtes Kuesten-Messsystem. Bei 20-70 m Beobachtungsdistanz ist eine 2.4 m Basis fuer praezise Tiefenmessung oft zu klein. Das Projekt darf daher die 3D-Wahrheit aus dem Simulator nicht mit einer im Kamerabild sicher rekonstruierbaren 3D-Position verwechseln.

## Layout

Koordinatensystem: Wasserflaeche ist XY, Z zeigt nach oben, Kamera-Cluster steht an Land/auf einer simulierten Plattform bei negativem Y. Die Hauptblickrichtung zeigt in den ROI.

```text
Draufsicht (schematisch, nicht massstabsgetreu)

                 simulierte Meeres-ROI
       +---------------------------------------+
       |       gemeinsame Sichtfelder          |
       |             /      |      \           |
       |            /       |       \          |
       +---------------------------------------+
              C-L           C-M          C-R
               <--- 1.2 m ---><--- 1.2 m --->
               <------ ca. 2.4 m Basis ------>
                  starrer/vermesser Rahmen
```

- **C-L und C-R:** Primaeres synchrones Stereopaar, gleiche nominelle Hoehe und aehnliche Brennweite. Richtwert Basis 2.4 m; fuer Simulation Parameterbereich 1.8-3.0 m untersuchen.
- **C-M:** Dritte Perspektive etwa mittig, optische Achse etwas steiler oder mit anderer Azimutrichtung. Sie liefert Redundanz bei Okklusion, ist aber nicht automatisch ein drittes Mitglied desselben rectifizierten Stereo-Paars.
- **Hoehe:** Als mittleres Testsetup 2.5-4 m ueber mittlerem Wasserstand parametrieren. Nicht direkt ueber einer realen Wasserflaeche aufstellen, solange mechanische und elektrische Sicherheit nicht professionell geklaert ist.
- **Sichtfeld:** Alle Kameras muessen die gesamte gemeinsame ROI ueberdecken; ausreichend Rand fuer Bewegung und Wellenverdeckung lassen. Extrem weitwinklige Optik vermeiden, wenn sie fuer den Test nicht explizit gebraucht wird, da starke Verzerrung Kalibrierung/Pixelauflosung verschlechtert.
- **Gemeinsame ROI:** Zunaechst eine simulierte Flaeche von etwa 8 x 6 m in mittlerer Entfernung rendern. Dies ist ein Debug-Massstab, keine Behauptung ueber realistische Kuestenabdeckung. Spaeter Bildwinkel, Entfernung und Pixelgroesse aus der tatsaechlichen Rendergeometrie ableiten.

## Warum nicht enger oder viel groesser?

- Eine Basis deutlich unter 1 m ist mechanisch bequem, liefert bei mittlerer bis grosser Entfernung aber geringe Disparitaet und damit schlechte Tiefenaufloesung.
- Eine Basis von etwa 2-3 m bleibt als ein Rahmen/kompakter Standort handhabbar und erzeugt gegenueber einer Webcam-Basis mehr geometrische Information.
- Eine viel groessere Basis kann die Tiefenmessung verbessern, erschwert aber gemeinsame Sichtfelder, Synchronisation, Kalibrierung und realistische kompakte Aufstellung; zugleich steigen Okklusionsunterschiede zwischen den Ansichten.
- Optimal ist die Basis nicht unabhaengig von Reichweite, Brennweite, Pixelauflosung und geforderter Tiefengenauigkeit. Darum wird 2.4 m als Startwert und nicht als universelles Optimum behandelt.

## Dreidimensionale Rekonstruktion: was sie kann und was nicht

### Primaerer Nutzen im Projekt

Der Simulator kennt die exakten Weltpositionen und Oberflaechenparameter. Fuer Training und Hauptauswertung sind diese **Simulator-Ground-Truth-Koordinaten** die Referenz. Die Kameraansichten werden daraus projiziert und degradiert. So kann getestet werden, welche Informationen in den Bildern ueberhaupt erhalten bleiben.

### Stereo als optionale Beobachtungs-Pipeline

Fuer den Kamera-Frontend-Prototyp kann aus C-L/C-R eine Stereo-Tiefenschaetzung erzeugt werden:

1. Intrinsische Parameter und Linsenverzerrung pro Kamera kalibrieren.
2. Extrinsische Positionen/Orientierungen relativ zu einem gemeinsamen starren Rahmen bestimmen.
3. Beide Kameras zeitlich synchronisieren und Stereo rectifizieren.
4. Korrespondenzen nur bei ausreichend texturierten, gleichzeitig sichtbaren Punkten verwenden.
5. Unsicherheit und Ablehnungsgrund fuer jede Schaetzung ausgeben; keine erzwungene 3D-Position bei fehlender Korrespondenz.

Auf Wasser sind klassische Stereoannahmen oft verletzt: spiegelnde Glanzlichter gehoeren nicht zu einem festen Oberflaechenpunkt, Wellen verschieben die Oberflaeche, Schaum/Textur veraendert sich, und die Person kann in einer Ansicht verdeckt sein. Bei nasser/unterwasser Sicht koennen Brechung und veraenderliche Grenzflaechen die einfache Pinhole-Kalibrierung zusaetzlich stoeren.

### Robuste Alternative fuer Position auf der Oberflaeche

Wenn die angenommene Position auf einer bekannten mittleren Wasser-Ebene liegt, kann pro kalibrierter Kamera ein Pixelstrahl mit der Ebene geschnitten werden. Das liefert eine **2D-Position auf der Referenzebene**, keine volle Stereo-Tiefenrekonstruktion und bei sichtbarer Wellenhoehe nur eine Naeherung. In der Simulation kann optional die lokale Wellenoberflaeche als zusaetzliche bekannte Information verwendet werden; im realen Bild ist sie nicht automatisch bekannt.

### Wichtig fuer die Bewertung

Getrennt ausweisen:

- `world_xyz_gt`: exakte Simulator-Wahrheit.
- `surface_xy_est`: Schaetzung aus Kamerakalibrierung plus Referenzebenenannahme.
- `stereo_xyz_est`: optionale Stereo-Schaetzung mit Konfidenz/Unsicherheit.

Keine Metrik darf eine Ground-Truth-Position als aus Kameras gemessene Position labeln. Evaluieren nach Distanz, Basis/Distanz-Verhaeltnis, Verdeckung und Glanzlicht.

## Geometrie und Synchronisation im Simulator

- Kameraparameter: intrinsische Matrix, Verzerrung, Pose, Bildgroesse, FPS und Belichtungs-/Shutter-Modell im Manifest speichern.
- Jede Kamera rendert denselben Simulationszeitpunkt. Frames ueber gemeinsamen Zeitstempel und Simulationsframe indizieren.
- Fuer kontrollierte Triangulations-Experimente optionale Synchronisationsabweichung, Rolling Shutter, Kamera-Jitter und Posefehler injizieren.
- Kalibrierung nicht nur ideal perfekt halten: Trainings-/Testepisoden koennen kleine Kalibrierfehler enthalten, aber jeweils getrennt protokolliert.
- Projektion anhand Blender-Kameramatrix gegen unabhaengige Testpunkte validieren. Tests decken Bildrand, ROI, unterschiedliche Tiefen und Wellenhoehe ab.
- Das Meer-Wellenfeld veraendert lokale Wasserhoehe, nicht die feste Kamerapose. Bewegliche Kameras bekommen eine eigene Pose pro Frame und muessen separat stabilisiert/kalibriert werden.

## Kalibrierungsablauf fuer spaetere physische Demo

Wenn spaeter ein physischer Aufbau genutzt wird, erst in einer trockenen, sicheren Testumgebung validieren:

1. Kameras starr montieren, Fokus/Zoom fixieren und Brennweite nicht mehr veraendern.
2. Synchronisation mit gemeinsamem Trigger oder sichtbarem Synchronisationsereignis pruefen.
3. Intrinsics mit geeignetem Kalibriermuster je Kamera bestimmen.
4. Extrinsics mit einem vermessenen gemeinsamen 3D-Kalibriertarget bestimmen; ein planarer Wasser-/Bodenmarker allein loest nicht jede Extrinsik-Mehrdeutigkeit.
5. Kontrollpunkte an mehreren Entfernungen und Hoehen messen und Reprojektionsfehler berichten.
6. Erst danach Stereo- und Ebenenschaetzungen aufzeichnen. Fehlerkurven gegen Distanz/Basis dokumentieren.

Ein realer Wasseraufbau benoetigt zusaetzliche standort-, strom-, wetter- und wasserschutzbezogene Sicherheitsplanung. Diese Doku ist keine Aufbau- oder Betriebserlaubnis.

## Simulationsparameter fuer die erste Studie

- Basisbreite: 1.8, 2.4 und 3.0 m.
- Kamerahoehe: 2.5, 3.2 und 4.0 m.
- ROI-Entfernungen und Objektpixelgroessen als unabhaengige Faktoren variieren; reale Messbarkeit ist vorab aus Brennweite/FOV und Projektion zu berechnen.
- Seitliche Konvergenz der Stereoachsen so waehlen, dass die ROI in beiden Bildern mit Rand sichtbar bleibt; als Startbereich grob 5-15 Grad je Kamera, danach aus Kalibrierung und Disparitaet optimieren.
- Dritte Kamera: zunaechst abweichender Blickwinkel mit zusaetzlicher Sicht auf die ROI. Vergleiche: Stereo-Paar allein gegen 3-Ansichten-Fusion, aber das 3-Ansichten-Verfahren ist ein spaeterer Bonus.
- Outputs: Reprojektionsfehler, Anteil triangulierbarer Frames, Positionsfehler gegen Simulator-GT und Verfuegbarkeit pro Sichtbedingung.

## 720p-Komposition und Ausschnitt

Der aktuelle Startframe ist **1280×720** mit voller Küstenansicht. Die Optik zielt auf `target_height=2.4 m` am ROI-Zentrum, statt steil auf die Wasserfläche; horizontaler Start-FOV 56°. Das dokumentierte Wasserband beginnt bei `y=317` und reicht bis unten: **1280×403 px (56 %)**. Das ist die modellierte Zone mit den Personen, keine pixelgenaue Wassersegmentierung. Der Renderer prüft für alle drei Kameras, dass das kalibrierte 3D-Testvolumen in dieses Band projiziert wird. Full-Frame-MP4s und Ground-Truth-Pixelkoordinaten bleiben unverändert; Clip- und Bild-Exporter begrenzen ihre Track-Crops auf das Band und skalieren es bei Sensor-Degradation mit.

## Entscheidung fuer die erste Implementierung

M0/M1 nutzen drei simulierte Kameras in einem Cluster von 2.4 m Breite und etwa 3.2 m Hoehe, mit C-L/C-R als synchronisiertem Stereo-Paar und C-M als zusaetzlicher Ansicht. Kamera- und Szenenmasse bleiben konfigurierbar. Die erste ML-Pipeline verwendet direkt sichtbare Einzel-/Mehrkamera-Clips und Ground-Truth-Labels; sie setzt Stereo nicht voraus. Stereo und Oberflaechenprojektion werden als separat bewertete optionale Features eingebaut, nachdem Rendering, Projektion und Annotationen validiert sind.
