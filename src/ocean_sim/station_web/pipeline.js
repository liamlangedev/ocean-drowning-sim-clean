'use strict';
/* Frame-level analysis views. They share the selected episode, the camera and the playback clock of station.js. */
const analysis = (() => {
  const get = (id) => document.getElementById(id);
  const titles = {
    yolo: 'YOLOX · Personenerkennung',
    labels: 'Personenlabels',
    map: 'Position im Wasser',
    model: 'Modellvorhersage',
  };
  const descriptions = {
    yolo: 'Türkis zeigt die YOLOX-Personenboxen mit Modellscore. Die gelben Referenzboxen kannst du zum Vergleich einblenden.',
    labels: 'Der Simulator liefert für jede Person ID, Bewegungsklasse und sichtbare Box je Kamera.',
    map: 'Aus den Boxmitten von mindestens zwei Kameras wird eine Position geschätzt. Punkt = Schätzung, Kreuz = bekannte Position im Simulator.',
    model: 'Die Bildbaseline DINOv2 bewertet die Personenausschnitte der mittleren Kamera. Vergleiche ihre Vorhersage mit der simulierten Klasse.',
  };
  const labelNames = {
    swimming: 'Schwimmen',
    treading_safe: 'Wassertreten',
    active_drowning: 'Aktive Notlage',
    passive_drowning: 'Passive Notlage',
  };
  let step = 'sim';
  let data;
  let sceneId;
  let frame = -1;

  function personBox(box, size, tag, variant) {
    const [width, height] = size;
    return SW.el('span', { class: variant ? `box ${variant}` : 'box', style: SW.boxStyle(box, width, height) }, SW.el('span', { class: 'box__tag', text: tag }));
  }

  function drawMap(people) {
    const canvas = get('plot');
    const ctx = canvas.getContext('2d');
    const x = (v) => 330 + 45 * v;
    const y = (v) => 140 - 33 * v;
    ctx.fillStyle = SW.token('--c-brand-soft', '#e2efec');
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.strokeStyle = SW.token('--c-border-strong', '#b3bdb3');
    ctx.lineWidth = 1;
    for (let i = -7; i <= 7; i++) {
      ctx.beginPath();
      ctx.moveTo(x(i), 0);
      ctx.lineTo(x(i), canvas.height);
      ctx.moveTo(0, y(i));
      ctx.lineTo(canvas.width, y(i));
      ctx.stroke();
    }
    ctx.font = '600 12px system-ui, sans-serif';
    const caption = 'Wasserfläche · Raster 1 m';
    const captionWidth = ctx.measureText(caption).width;
    ctx.fillStyle = SW.token('--c-surface', '#ffffff');
    ctx.fillRect(8, 8, captionWidth + 12, 20);
    ctx.fillStyle = SW.token('--c-text-2', '#43544d');
    ctx.fillText(caption, 14, 22);
    for (const person of people) {
      const [a, b] = person.truth_xy_m;
      ctx.strokeStyle = SW.token('--c-accent', '#c2410c');
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(x(a) - 4, y(b) - 4);
      ctx.lineTo(x(a) + 4, y(b) + 4);
      ctx.moveTo(x(a) - 4, y(b) + 4);
      ctx.lineTo(x(a) + 4, y(b) - 4);
      ctx.stroke();
      if (person.status === 'ok') {
        const [u, v] = person.xyz_m;
        ctx.beginPath();
        ctx.fillStyle = SW.token('--c-brand', '#0e5a54');
        ctx.arc(x(u), y(v), 4, 0, 2 * Math.PI);
        ctx.fill();
      }
      ctx.fillStyle = SW.token('--c-text', '#14211f');
      ctx.font = '12px system-ui, sans-serif';
      ctx.fillText(person.actor_id, x(a) + 9, y(b) - 6);
    }
  }

  function readoutFor(index, people, size) {
    if (step === 'yolo') {
      const detections = data.yolo?.frames[camera]?.[index];
      for (const [x0, y0, x1, y1, score] of detections || []) {
        get('boxes').append(personBox([x0, y0, x1, y1], size, SW.percent(score, 0), 'box--detect'));
      }
      const result = SW.el('div', { class: 'stack' });
      result.append(
        SW.el('p', {
          class: 'muted small',
          text: detections
            ? `${detections.length} Personenboxen von YOLOX · ${people.filter((p) => p.boxes[camera]).length} sichtbare Referenzboxen · Score-Schwelle ${SW.fmt(data.yolo.threshold)} · Treffer je Renderer unter „Auswertung“.`
            : 'Für diesen Clip fehlt der YOLO-Lauf.',
        }),
      );
      const tracks = data.yolo?.tracks?.[camera]?.[index] || [];
      if (tracks.length) {
        result.append(
          SW.table(
            [{ label: 'Track dieser Kamera' }, { label: 'Status' }, { label: 'Letzter Score', numeric: true }],
            tracks.map((t) => [`T${t.id}`, t.state === 'lost' ? `${t.frames_lost} Bilder ohne Treffer` : 'Im Bild', SW.fmt(t.score)]),
          ),
        );
      }
      return result;
    }
    if (step === 'labels') {
      return SW.table(
        [{ label: 'ID' }, { label: 'Klasse im Simulator' }, { label: 'Bewegung' }, { label: 'Sichtbar in' }],
        people.map((p) => [
          p.actor_id,
          labelNames[p.label],
          p.motion,
          Object.keys(p.boxes)
            .filter((cam) => p.boxes[cam])
            .join(' · ') || 'Verdeckt',
        ]),
      );
    }
    if (step === 'map') {
      drawMap(people);
      return SW.table(
        [{ label: 'ID' }, { label: 'Abstand zum Turm', numeric: true }, { label: 'Lagefehler', numeric: true }],
        people.map((p) => [
          p.actor_id,
          p.status === 'ok' ? `${SW.fmt(p.range_m)} m` : 'Zu wenige Ansichten',
          p.status === 'ok' ? `${SW.fmt(p.error_xy_m)} m` : '–',
        ]),
      );
    }
    if (data.scores.length) {
      return SW.table(
        [{ label: 'ID' }, { label: 'Simulation' }, { label: 'Vorhersage C-M' }, { label: 'Modellscore', numeric: true }],
        people.map((p) => {
          const scores = data.scores[index]?.[p.actor_id];
          if (!scores) return [p.actor_id, labelNames[p.label], 'Kein Bildscore', '–'];
          const best = Math.max(...scores);
          return [p.actor_id, labelNames[p.label], labelNames[data.score_labels[scores.indexOf(best)]], SW.percent(best)];
        }),
      );
    }
    return SW.el('p', {
      class: 'muted small',
      text: 'Für dieses Bild liegen keine gespeicherten Klassifikationsscores vor. Wähle eine der acht Pilotepisoden.',
    });
  }

  function render(force = false, time = video.currentTime) {
    get('inspect').hidden = step === 'sim';
    if (step === 'sim' || !data) return;
    const index = Math.min(data.frames.length - 1, Math.max(0, Math.floor(time * data.fps + 0.00001)));
    if (!force && index === frame) return;
    frame = index;
    const people = data.frames[index];
    get('frame').textContent = `Bild ${index + 1} / ${data.frames.length} · ${SW.fmt(index / data.fps)} s`;
    get('scrub').value = index;
    const size = data.sizes[camera];
    get('boxes').replaceChildren();
    const showTruth = step !== 'yolo' || get('show-reference').checked;
    if (showTruth) {
      for (const person of people) {
        const box = person.boxes[camera];
        if (box) get('boxes').append(personBox(box, size, person.actor_id));
      }
    }
    get('readout').replaceChildren(readoutFor(index, people, size));
  }

  function describe() {
    const base = descriptions[step] || '';
    const missing = step === 'yolo' && !data?.yolo;
    get('step-desc').textContent = base ? base + (missing ? ' · YOLO-Lauf für diese Szene noch nicht vorhanden.' : '') : '';
  }

  function setStep(next) {
    step = next;
    get('boxes').replaceChildren();
    SW.setPressed(document.querySelectorAll('[data-step]'), (button) => button.dataset.step === step);
    get('step-title').textContent = titles[step] || '';
    describe();
    get('plot').hidden = step !== 'map';
    get('reference-toggle').hidden = step !== 'yolo';
    get('view-all-scores').hidden = step !== 'model';
    render(true);
  }

  function metricCard(title, badge, description, table) {
    return SW.el(
      'article',
      { class: 'card' },
      SW.el('div', { class: 'card__head' }, SW.el('h3', { class: 'card__title', text: title }), badge && SW.el('span', { class: 'badge badge--warn', text: badge })),
      SW.el('div', { class: 'card__body' }, description && SW.el('p', { class: 'muted small', text: description }), table),
    );
  }

  for (const button of document.querySelectorAll('[data-step]')) button.addEventListener('click', () => setStep(button.dataset.step));
  get('show-reference').addEventListener('change', () => render(true));
  get('view-all-scores').addEventListener('click', () => {
    if (!data?.scores.length) return;
    const scores = data.scores[frame] || {};
    const rows = Object.entries(scores).map(([id, probs]) => [id, ...probs.map((p) => SW.percent(p))]);
    get('readout').append(SW.table([{ label: 'ID' }, ...data.score_labels.map((label) => ({ label: labelNames[label] || label, numeric: true }))], rows));
  });
  get('scrub').addEventListener('input', () => {
    if (!data) return;
    video.pause();
    video.currentTime = Number(get('scrub').value) / data.fps;
    render(true);
  });
  video.addEventListener('seeked', () => render(true));
  if (video.requestVideoFrameCallback) {
    const draw = (_, meta) => {
      render(false, meta.mediaTime);
      video.requestVideoFrameCallback(draw);
    };
    video.requestVideoFrameCallback(draw);
  } else {
    video.addEventListener('timeupdate', () => render());
  }

  async function load(scene) {
    if (sceneId === scene.id && data) {
      render(true);
      return;
    }
    sceneId = scene.id;
    data = undefined;
    frame = -1;
    get('boxes').replaceChildren();
    get('readout').replaceChildren(SW.el('p', { class: 'muted small', text: 'Bilddaten werden geladen …' }));
    get('frame').textContent = '';
    try {
      const response = await fetch(`media/${encodeURIComponent(scene.id)}/pipeline.json`);
      if (!response.ok) throw new Error('Bilddaten fehlen');
      const loaded = await response.json();
      if (sceneId !== scene.id) return;
      data = loaded;
      get('scrub').max = data.frames.length - 1;
      describe();
      render(true);
    } catch {
      if (sceneId === scene.id) {
        get('readout').replaceChildren(SW.el('p', { class: 'muted small', text: 'Bilddaten konnten nicht geladen werden.' }));
      }
    }
  }

  function overview(catalog) {
    const metrics = get('metrics');
    if (catalog.detection_counts && Object.keys(catalog.detection_counts).length) {
      const counts = Object.entries(catalog.detection_counts).map(([kind, [hits, predictions, truth]]) => [
        kind === 'preview' ? 'Rastervorschau' : 'Blender',
        hits,
        predictions,
        truth,
        truth ? SW.percent(hits / truth) : '–',
      ]);
      metrics.append(
        metricCard(
          'YOLOX · Referenzvergleich auf synthetischen Boxen (IoU ≥ 0,5)',
          'Vorläufig',
          'Dies ist eine vorläufige Demo-Prüfung, keine unabhängige Testmessung. Die 24-Bild-Vorschauen nutzen einen anderen Renderer als die Blender-Pilotvideos; Verdeckungen und Szenen sind nicht gleich verteilt.',
          SW.table(
            [
              { label: 'Renderer' },
              { label: 'Treffer', numeric: true },
              { label: 'YOLO-Vorhersagen', numeric: true },
              { label: 'Simulationsboxen', numeric: true },
              { label: 'Treffer/Referenz', numeric: true },
            ],
            counts,
          ),
        ),
      );
    }
    const rows = (catalog.metrics || []).map((m) => [m.name, m.unit, SW.fmt(m.val, 3), SW.fmt(m.test, 3)]);
    metrics.append(
      metricCard(
        'Klassifikation',
        null,
        'Gespeicherte Messwerte der Baselines und der Bildbaseline. Alle Werte gelten nur für synthetische Szenen.',
        rows.length
          ? SW.table(
              [{ label: 'Modell' }, { label: 'Eingabe' }, { label: 'Val · Macro-F1', numeric: true }, { label: 'Test · Macro-F1', numeric: true }],
              rows,
            )
          : SW.el('div', { class: 'empty' }, SW.el('p', { class: 'empty__title', text: 'Keine gespeicherten Metriken' }), SW.el('p', { text: 'Dieser Demo-Ordner enthält keine Klassifikationsmesswerte.' })),
      ),
    );
  }

  return { load, overview };
})();
