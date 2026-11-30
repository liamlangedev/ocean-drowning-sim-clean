"""Build the self-contained presentation page (problem → solution → live demo → results) from a rendered pilot.

    python scripts/build_presentation.py outputs/hd --auto-teachable outputs/hd/auto-teachable --output outputs/presentation
"""
import argparse
import json
from pathlib import Path
import shutil

CLASSES = {'swimming': ('Schwimmen', '#61dafb'), 'treading_safe': ('Wassertreten (sicher)', '#91f581'),
           'active_drowning': ('Aktives Ertrinken', '#ffad50'), 'passive_drowning': ('Passives Ertrinken', '#ef87eb')}
CONDITIONS = {'variable': 'Wechselnde See', 'low_variation': 'Ruhige See', 'holdout': 'Hoher Seegang (nie trainiert)'}

PAGE = r'''<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ocean Drowning Sim – Demo</title>
<style>
:root{color-scheme:dark;--plane:#0d0d0d;--surface-1:#1a1a19;--surface-2:#222221;--text-primary:#f0efec;--text-secondary:#c3c2b7;
--text-muted:#898781;--grid:#2c2c2a;--axis:#383835;--ring:rgba(255,255,255,.10);--series-1:#3987e5;--accent:#6da7ec}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--plane);color:var(--text-primary);font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
a{color:var(--accent)}
nav{position:fixed;inset:0 0 auto 0;z-index:20;display:flex;gap:26px;align-items:center;padding:14px 32px;
background:rgba(13,13,13,.72);backdrop-filter:blur(14px);border-bottom:1px solid var(--ring);font-size:14px}
nav b{margin-right:auto;letter-spacing:.02em}nav a{color:var(--text-secondary);text-decoration:none}nav a:hover{color:var(--text-primary)}
.hero{position:relative;height:100vh;min-height:620px;display:flex;align-items:flex-end;overflow:hidden}
.hero video{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
.hero::after{content:"";position:absolute;inset:0;background:linear-gradient(180deg,rgba(13,13,13,.25) 0%,rgba(13,13,13,.05) 35%,rgba(13,13,13,.92) 88%,var(--plane) 100%)}
.hero .in{position:relative;z-index:2;max-width:1160px;margin:0 auto;padding:0 32px 72px;width:100%}
.chip{display:inline-flex;gap:8px;align-items:center;padding:6px 14px;border-radius:99px;border:1px solid var(--ring);
background:rgba(26,26,25,.7);backdrop-filter:blur(8px);font-size:13px;color:var(--text-secondary)}
h1{font-size:clamp(40px,6.4vw,84px);line-height:1.02;margin:18px 0 16px;font-weight:650;letter-spacing:-.025em;max-width:13ch}
.lead{font-size:clamp(17px,1.7vw,22px);color:var(--text-secondary);max-width:56ch;margin:0}
section{max-width:1160px;margin:0 auto;padding:96px 32px 0;scroll-margin-top:20px}
html.flat{scroll-behavior:auto}html.flat .hero{height:760px;min-height:0}html.flat nav{position:absolute}
.eyebrow{font-size:13px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent);margin:0 0 10px}
h2{font-size:clamp(28px,3.4vw,44px);line-height:1.1;margin:0 0 14px;letter-spacing:-.02em;font-weight:650;max-width:30ch}
.sub{color:var(--text-secondary);max-width:68ch;margin:0 0 36px;font-size:18px}
.grid3{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px}
.card{background:var(--surface-1);border:1px solid var(--ring);border-radius:16px;padding:26px}
.card h3{margin:0 0 8px;font-size:19px;font-weight:600}.card p{margin:0;color:var(--text-secondary)}
.num{font-size:13px;color:var(--text-muted);margin-bottom:14px;font-variant-numeric:tabular-nums}
.flow{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;counter-reset:s}
.flow .card{padding:20px;position:relative}.flow .card::before{counter-increment:s;content:counter(s);display:grid;place-items:center;
width:28px;height:28px;border-radius:50%;background:var(--series-1);color:#fff;font-size:14px;font-weight:600;margin-bottom:14px}
.flow h3{font-size:16px}.flow p{font-size:14px}
.stage{background:var(--surface-1);border:1px solid var(--ring);border-radius:20px;overflow:hidden}
.stage video{display:block;width:100%;aspect-ratio:16/9;background:#000}
.bar{display:flex;flex-wrap:wrap;gap:14px 28px;align-items:center;padding:16px 20px;border-top:1px solid var(--ring)}
.seg{display:inline-flex;background:var(--plane);border:1px solid var(--ring);border-radius:10px;padding:3px}
.seg button{all:unset;cursor:pointer;padding:7px 14px;border-radius:7px;font-size:14px;color:var(--text-secondary)}
.seg button[aria-pressed=true]{background:var(--surface-2);color:var(--text-primary);box-shadow:0 0 0 1px var(--ring)}
.seg button:focus-visible{outline:2px solid var(--accent)}
.key{display:flex;flex-wrap:wrap;gap:8px 18px;font-size:14px;color:var(--text-secondary);margin-left:auto}
.key i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:7px;border:2px solid currentColor;background:transparent;vertical-align:-1px}
.note{color:var(--text-muted);font-size:14px;margin:14px 2px 0}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;margin-bottom:16px}
.tile .v{font-size:44px;font-weight:600;letter-spacing:-.02em;line-height:1.1}.tile .l{color:var(--text-secondary);font-size:14px;margin-top:6px}
.chart h3{margin:0 0 4px}.chart .d{color:var(--text-muted);font-size:14px;margin:0 0 22px}
.rows{position:relative;display:grid;gap:14px;padding-bottom:26px}
.row{display:grid;grid-template-columns:210px 1fr;align-items:center;gap:14px;position:relative;z-index:1}
.row .n{color:var(--text-secondary);font-size:14px;text-align:right}
.track{position:relative;height:28px;display:flex;align-items:center;cursor:default}
.fill{height:20px;background:var(--series-1);border-radius:0 4px 4px 0;min-width:2px}
.val{margin-left:8px;font-size:14px;font-weight:600;font-variant-numeric:tabular-nums}
.axis{position:absolute;left:224px;right:0;top:0;bottom:0;pointer-events:none}
.axis span{position:absolute;top:0;bottom:22px;width:1px;background:var(--grid)}.axis span:first-child{background:var(--axis)}
.axis em{position:absolute;bottom:0;transform:translateX(-50%);font-style:normal;font-size:12px;color:var(--text-muted);font-variant-numeric:tabular-nums}
.cm{display:grid;grid-template-columns:auto repeat(4,1fr);gap:2px;font-size:13px}
.cm .h{color:var(--text-muted);padding:6px 8px;text-align:center}.cm .r{color:var(--text-secondary);padding:6px 10px 6px 0;text-align:right;align-self:center}
.cm .c{aspect-ratio:1.9;display:grid;place-items:center;border-radius:4px;font-weight:600;font-variant-numeric:tabular-nums;font-size:15px}
details{margin-top:18px;color:var(--text-secondary);font-size:14px}summary{cursor:pointer;color:var(--text-muted)}
table{border-collapse:collapse;width:100%;margin-top:10px;font-variant-numeric:tabular-nums}td,th{padding:7px 10px;border-bottom:1px solid var(--grid);text-align:left}
th{color:var(--text-muted);font-weight:500}
#tip{position:fixed;z-index:50;pointer-events:none;background:#2c2c2a;border:1px solid var(--ring);border-radius:8px;padding:8px 11px;
font-size:13px;box-shadow:0 8px 24px rgba(0,0,0,.5);opacity:0;transition:opacity .1s;max-width:280px}#tip b{display:block}
#tip span{color:var(--text-secondary)}
.limits{border-left:3px solid #fab219;border-radius:4px 16px 16px 4px}
footer{max-width:1160px;margin:0 auto;padding:72px 32px 56px;color:var(--text-muted);font-size:14px}
@media(max-width:900px){.grid3,.grid2,.tiles,.flow{grid-template-columns:1fr}.row{grid-template-columns:130px 1fr}.axis{left:144px}nav a{display:none}}
</style></head><body>
<nav><b>Ocean Drowning Sim</b><a href="#problem">Problem</a><a href="#loesung">Lösung</a><a href="#demo">Live-Demo</a><a href="#ergebnisse">Ergebnisse</a><a href="#grenzen">Grenzen</a></nav>

<header class="hero"><video src="media/hero.mp4" autoplay loop muted playsinline></video><div class="in">
<span class="chip">Forschungsdemo · 100 % synthetische Daten · kein Alarmsystem</span>
<h1>Ein Meer aus dem Rechner.</h1>
<p class="lead">Wir simulieren Menschen im Meer, lassen die Simulation ihre eigenen Labels schreiben und trainieren darauf ein Modell, das vier Bewegungsmuster im Wasser unterscheidet.</p>
</div></header>

<section id="problem"><p class="eyebrow">Das Problem</p><h2>Für Notlagen im Meer gibt es keine Trainingsdaten.</h2>
<p class="sub">Ein Modell lernt nur, was es gesehen hat. Genau diese Szenen kann man aber weder filmen noch stellen.</p>
<div class="grid3">
<div class="card"><div class="num">01</div><h3>Keine Aufnahmen</h3><p>Echte Videos von Ertrinkenden sind selten, sensibel und nie in der Menge vorhanden, die ein Videomodell braucht.</p></div>
<div class="card"><div class="num">02</div><h3>Wellen bewegen jeden</h3><p>Auch ein sicherer Schwimmer hebt und senkt sich. Auf- und Abbewegung allein unterscheidet eine Notlage nicht von Seegang.</p></div>
<div class="card"><div class="num">03</div><h3>Labels von Hand scheitern</h3><p>Köpfe sind wenige Pixel groß und verschwinden hinter Wellen. Niemand kann pro Bild zuverlässig Position und Sichtbarkeit einzeichnen.</p></div>
</div></section>

<section id="loesung"><p class="eyebrow">Die Lösung</p><h2>Wir bauen das Meer selbst, samt Wahrheit.</h2>
<p class="sub">Aus einer Zahl (Seed) entsteht eine komplette Szene. Weil wir sie selbst erzeugen, kennen wir für jedes Bild die exakte Wahrheit, ohne dass ein Mensch etwas markiert.</p>
<div class="flow">
<div class="card"><h3>Physik</h3><p>Wellenfeld und vier Bewegungsmuster als nachrechenbare Zustandsautomaten.</p></div>
<div class="card"><h3>3D-Render</h3><p>Blender rendert die Szene aus drei Küstenkameras in 720p.</p></div>
<div class="card"><h3>Automatische Labels</h3><p>3D-Position, Sichtbarkeit und Box pro Person und Bild, direkt aus der Simulation.</p></div>
<div class="card"><h3>Schlechte Kamera</h3><p>Rauschen, Unschärfe, Glanzlichter und Kompression wie bei echter Überwachung.</p></div>
<div class="card"><h3>Training</h3><p>Vortrainierte Modelle lernen auf getrennten Episoden; getestet wird auf ungesehener See.</p></div>
</div></section>

<section id="demo"><p class="eyebrow">Live-Demo</p><h2>Was die Kamera sieht und was die Simulation weiß.</h2>
<p class="sub">Dieselbe Szene in drei Ansichten. Umschalten zeigt, wie aus einem Kamerabild ein gelabeltes Trainingsbeispiel wird.</p>
<div class="stage"><video id="player" autoplay loop muted playsinline controls></video>
<div class="bar">
<div class="seg" id="ep" role="group" aria-label="Szene"></div>
<div class="seg" id="view" role="group" aria-label="Ansicht"></div>
<div class="key" id="key"></div>
</div></div>
<p class="note">Rahmenfarben im Video = Klassen der Legende. Untergetauchte Körperteile bekommen bewusst keine Box: Die Simulation markiert nur, was die Kamera wirklich sehen kann.
· <a href="http://127.0.0.1:8080" target="_blank" rel="noopener">Interaktives Replay mit allen 8 Episoden öffnen</a></p></section>

<section id="ergebnisse"><p class="eyebrow">Ergebnisse</p><h2>Der erste Pilot funktioniert Ende zu Ende.</h2>
<p class="sub">Acht Episoden, nach Episode getrennt in Training, Validierung und Test. Alle Zahlen gelten nur innerhalb der Simulation.</p>
<div class="tiles" id="tiles"></div>
<div class="grid2">
<div class="card chart"><h3>Wie gut erkennt ein Bildmodell die Klassen?</h3><p class="d">Macro-F1 auf dem Testsplit, 0 bis 1</p><div class="rows" id="c-models"></div></div>
<div class="card chart"><h3>Schwere See ist schwerer</h3><p class="d">Macro-F1 des Bildmodells nach Seebedingung, Testsplit</p><div class="rows" id="c-cond"></div></div>
<div class="card chart"><h3>Welche Klasse wird gefunden?</h3><p class="d">Recall je Klasse, Bildmodell, Testsplit</p><div class="rows" id="c-recall"></div></div>
<div class="card chart"><h3>Was wird womit verwechselt?</h3><p class="d">Anzahl Testbilder · Zeile = Wahrheit, Spalte = Vorhersage</p><div class="cm" id="c-cm"></div></div>
</div>
<details><summary>Zahlen als Tabelle</summary><div id="tables"></div></details>
</section>

<section id="grenzen"><p class="eyebrow">Einordnung</p><h2>Was diese Demo zeigt und was nicht.</h2>
<div class="grid2">
<div class="card"><h3>Gezeigt</h3><p>Die komplette Kette läuft automatisch und reproduzierbar: Szene, Render, Labels, Datensatz, Training, Auswertung, Replay. Gleicher Seed ergibt identische Labels.</p></div>
<div class="card limits"><h3>Nicht gezeigt</h3><p>Keine Aussage über echte Menschen oder echte Notfälle. Die Figuren und Bewegungen sind stilisiert, der Pilot ist klein, und gute Werte in der Simulation belegen keine Erkennung in der Realität.</p></div>
</div></section>
<footer>Ocean Drowning Sim · Blender __BLENDER__ · Cycles · vollständig prozedural, keine externen Assets · Datenstand: __STAMP__</footer>
<div id="tip"></div>

<script>
if (location.search.includes('flat')) document.documentElement.classList.add('flat');  // static review/print mode
const D = __DATA__;
const $ = s => document.querySelector(s), el = (t, c, h) => { const e = document.createElement(t); if (c) e.className = c; if (h != null) e.innerHTML = h; return e; };
const fmt = v => v.toFixed(2).replace('.', ',');
// --- demo switcher
let ep = D.episodes[0].id, view = 'clean';
const views = [['clean', 'Kamerabild'], ['overlay', 'Wahrheit der Simulation'], ['degraded', 'Schlechte Kamera']];
function seg(root, items, get, set) {
  items.forEach(([id, label]) => { const b = el('button', '', label); b.onclick = () => { set(id); paint(); }; b.dataset.id = id; root.append(b); });
  return () => root.querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', b.dataset.id === get()));
}
const s1 = seg($('#ep'), D.episodes.map(e => [e.id, e.label]), () => ep, v => ep = v);
const s2 = seg($('#view'), views, () => view, v => view = v);
function paint() { s1(); s2(); const p = $('#player'), t = p.currentTime; p.src = `media/${ep}-${view}.mp4`; p.play().catch(() => {}); }
paint();
D.classes.forEach(c => $('#key').append(el('span', '', `<i style="color:${c.color}"></i>${c.label}`)));
// --- tooltip
const tip = $('#tip');
function hover(node, title, body) {
  node.addEventListener('pointermove', e => { tip.innerHTML = `<b>${title}</b><span>${body}</span>`; tip.style.opacity = 1;
    tip.style.left = Math.min(e.clientX + 14, innerWidth - 300) + 'px'; tip.style.top = (e.clientY + 16) + 'px'; });
  node.addEventListener('pointerleave', () => tip.style.opacity = 0);
}
// --- stat tiles
D.tiles.forEach(t => $('#tiles').append(el('div', 'card tile', `<div class="v">${t.value}</div><div class="l">${t.label}</div>`)));
// --- bars (single series, one hue; value at the tip, hairline grid)
function bars(sel, rows) {
  const root = $(sel), axis = el('div', 'axis');
  [0, .25, .5, .75, 1].forEach(t => { const g = el('span'); g.style.left = `calc(${t} * (100% - 52px))`; axis.append(g);
    const l = el('em', '', fmt(t)); l.style.left = `calc(${t} * (100% - 52px))`; axis.append(l); });
  root.append(axis);
  rows.forEach(r => { const row = el('div', 'row'); row.append(el('div', 'n', r.name));
    const tr = el('div', 'track'), f = el('div', 'fill'); f.style.width = `calc(${r.value} * (100% - 52px))`;
    tr.append(f, el('span', 'val', fmt(r.value))); hover(tr, r.name, r.tip || `Wert ${fmt(r.value)}`); row.append(tr); root.append(row); });
}
bars('#c-models', D.models); bars('#c-cond', D.conditions); bars('#c-recall', D.recall);
// --- confusion matrix (sequential blue; near zero recedes into the surface)
const ramp = ['#1f2a3a', '#0d366b', '#104281', '#184f95', '#1c5cab', '#256abf', '#3987e5', '#5598e7', '#86b6ef'];
const cm = $('#c-cm'), max = Math.max(...D.cm.flat());
cm.append(el('div'));
D.classes.forEach(c => cm.append(el('div', 'h', c.short)));
D.cm.forEach((row, i) => { cm.append(el('div', 'r', D.classes[i].short));
  row.forEach((n, j) => { const k = Math.round(n / max * (ramp.length - 1)), c = el('div', 'c', n);
    c.style.background = n ? ramp[k] : 'transparent'; c.style.boxShadow = n ? '' : 'inset 0 0 0 1px var(--grid)';
    c.style.color = k >= 7 ? '#0b0b0b' : '#ffffff';
    hover(c, `${n} von ${row.reduce((a, b) => a + b)} Bildern`, `Wahrheit: ${D.classes[i].label}<br>Vorhersage: ${D.classes[j].label}`); cm.append(c); }); });
// --- table view
const tb = (head, rows) => `<table><tr>${head.map(h => `<th>${h}</th>`).join('')}</tr>${rows.map(r => `<tr>${r.map(c => `<td>${c}</td>`).join('')}</tr>`).join('')}</table>`;
$('#tables').innerHTML = tb(['Modell', 'Macro-F1 Test'], D.models.map(r => [r.name, fmt(r.value)])) +
  tb(['Seebedingung', 'Macro-F1'], D.conditions.map(r => [r.name, fmt(r.value)])) + tb(['Klasse', 'Recall'], D.recall.map(r => [r.name, fmt(r.value)])) +
  tb(['Wahrheit \\ Vorhersage', ...D.classes.map(c => c.short)], D.cm.map((r, i) => [D.classes[i].short, ...r]));
</script></body></html>
'''


def collect(pilot, auto_teachable, output, calm='ep-00000201', rough='ep-00000203'):
    """Copy the demo media into output/media and return (data, episode metadata, auto-teachable report)."""
    pilot, auto_teachable, output = Path(pilot), Path(auto_teachable), Path(output)
    manifest = json.loads((pilot/'dataset/manifest.json').read_text(encoding='utf-8'))
    auto = json.loads((auto_teachable/'results.json').read_text(encoding='utf-8'))
    base = json.loads((pilot/'baselines.json').read_text(encoding='utf-8'))
    test = auto['reports']['test']
    media = output/'media'
    if output.exists():
        shutil.rmtree(output)
    media.mkdir(parents=True)
    metas = {}
    for eid in (calm, rough):
        root = pilot/'dataset/episodes'/eid
        metas[eid] = json.loads((root/'episode.json').read_text(encoding='utf-8'))
        for kind in ('clean', 'overlay', 'degraded'):
            shutil.copy(root/'videos'/f'C-M-{kind}.mp4', media/f'{eid}-{kind}.mp4')
    shutil.copy(media/f'{calm}-clean.mp4', media/'hero.mp4')
    frames = sum(json.loads((pilot/'dataset'/e['metadata']).read_text(encoding='utf-8'))['config']['frames'] for e in manifest['episodes'])
    metrics = test['clip_metrics']
    labels = metrics['labels']
    data = {
        'episodes': [{'id': calm, 'label': f"Leichte See ({metas[calm]['config']['wave']['amplitude']:.2f} m)".replace('.', ',')},
                     {'id': rough, 'label': f"Hoher Seegang ({metas[rough]['config']['wave']['amplitude']:.2f} m)".replace('.', ',')}],
        'classes': [{'key': k, 'label': CLASSES[k][0], 'short': CLASSES[k][0].split(' (')[0], 'color': CLASSES[k][1]} for k in labels],
        'counts': {'episodes': len(manifest['episodes']), 'images': frames*3, 'train_images': auto['settings']['train_images'],
                   'test_images': metrics['count'], 'macro_f1': metrics['macro_f1']},
        'tiles': [{'value': str(len(manifest['episodes'])), 'label': 'Episoden, jede mit eigenem Seed'},
                  {'value': f'{frames*3:,}'.replace(',', '.'), 'label': 'gerenderte 720p-Bilder aus 3 Kameras'},
                  {'value': '100 %', 'label': 'der Labels automatisch aus der Simulation'},
                  {'value': f"{metrics['macro_f1']:.2f}".replace('.', ','), 'label': 'Macro-F1 des Bildmodells auf ungesehenen Episoden'}],
        'models': [{'key': 'majority', 'name': 'Mehrheitsklasse raten', 'value': base['majority']['test']['clip_metrics']['macro_f1'],
                    'tip': 'Immer dieselbe Klasse vorhersagen: die Untergrenze.'},
                   {'key': 'image', 'name': 'Bildmodell (Einzelbild)', 'value': metrics['macro_f1'],
                    'tip': f"Eingefrorener DINOv2-Backbone mit kleinem Kopf nach Teachable-Machine-Rezept, trainiert auf {auto['settings']['train_images']} Bildern."},
                   {'key': 'sim', 'name': 'Simulator-Bewegung (Obergrenze)', 'value': base['kinematic_gt_nearest_centroid']['test']['clip_metrics']['macro_f1'],
                    'tip': 'Nutzt die exakte 3D-Bewegung aus der Simulation statt des Kamerabilds. Zeigt, dass die Klassen sauber definiert sind.'}],
        'conditions': [{'key': k, 'name': CONDITIONS[k], 'value': test['by_condition'][k]['macro_f1'],
                        'tip': f"{test['by_condition'][k].get('count', '')} Testbilder".strip()} for k in ('low_variation', 'variable', 'holdout')
                       if k in test['by_condition']],
        'recall': [{'key': k, 'name': CLASSES[k][0], 'value': metrics['per_class'][k]['recall'],
                    'tip': f"{round(metrics['per_class'][k]['recall']*metrics['per_class'][k]['support'])} von {metrics['per_class'][k]['support']} Testbildern erkannt"}
                   for k in labels],
        'cm': metrics['confusion_matrix'],
    }
    return data, metas[calm], auto


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pilot', type=Path, help='Pilotordner mit dataset/ und baselines.json')
    p.add_argument('--auto-teachable', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--calm', default='ep-00000201')
    p.add_argument('--rough', default='ep-00000203')
    a = p.parse_args()
    data, any_meta, auto = collect(a.pilot, a.auto_teachable, a.output, a.calm, a.rough)
    html = (PAGE.replace('__DATA__', json.dumps(data, ensure_ascii=False)).replace('__BLENDER__', any_meta['blender'])
            .replace('__STAMP__', f"{any_meta['asset_version']}, Manifest {auto['settings']['dataset_manifest_sha256'][:10]}"))
    (a.output/'index.html').write_text(html, encoding='utf-8')
    print(a.output/'index.html')


if __name__ == '__main__':
    main()
