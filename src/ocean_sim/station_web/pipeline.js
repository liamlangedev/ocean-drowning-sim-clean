// Frame-level views share the selected episode, camera and playback clock.
const analysis = (() => {
  const get = id => document.getElementById(id);
  const titles = {yolo: 'YOLOX · Personenerkennung', labels: 'Personenlabels', map: 'Position im Wasser', model: 'Modellvorhersage'};
  const descriptions = {
    yolo: 'Türkis zeigt die YOLO-Personenboxen mit Modellscore. Die gelben Referenzboxen kannst du zum Vergleich einblenden.',
    labels: 'Der Simulator liefert für jede Person ID, Bewegungsklasse und sichtbare Box je Kamera.',
    map: 'Aus den Boxmitten von mindestens zwei Kameras wird eine Position geschätzt. Punkt = Schätzung, Kreuz = bekannte Position im Simulator.',
    model: 'Die Bildbaseline DINOv2 bewertet die Personenausschnitte der mittleren Kamera. Vergleiche ihre Vorhersage mit der simulierten Klasse.'
  };
  let step = 'sim', data, sceneId, frame = -1;
  const de = (n, digits = 2) => n.toLocaleString('de-DE', {maximumFractionDigits: digits});
  function table(headers, rows) {
    const tab = document.createElement('table');
    const head = tab.createTHead().insertRow();
    for (const text of headers) head.append(element('th', text));
    const body = tab.createTBody();
    for (const row of rows) {
      const tr = body.insertRow();
      for (const value of row) tr.insertCell().textContent = value;
    }
    return tab;
  }
  function drawMap(people) {
    const ctx = get('plot').getContext('2d');
    const x = v => 330 + 45*v, y = v => 140 - 33*v;
    ctx.fillStyle = '#deede5'; ctx.fillRect(0, 0, 660, 280);
    ctx.strokeStyle = '#bdd3c8'; ctx.lineWidth = 1;
    for (let i = -7; i <= 7; i++) {
      ctx.beginPath(); ctx.moveTo(x(i), 0); ctx.lineTo(x(i), 280);
      ctx.moveTo(0, y(i)); ctx.lineTo(660, y(i)); ctx.stroke();
    }
    ctx.font = '14px system-ui'; ctx.fillStyle = '#284f50';
    ctx.fillText('Wasserfläche · Raster 1 m', 12, 21);
    for (const person of people) {
      const [a, b] = person.truth_xy_m;
      ctx.strokeStyle = '#996135'; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(x(a)-4,y(b)-4); ctx.lineTo(x(a)+4,y(b)+4);
      ctx.moveTo(x(a)-4,y(b)+4); ctx.lineTo(x(a)+4,y(b)-4); ctx.stroke();
      if (person.status === 'ok') {
        const [u,v] = person.xyz_m;
        ctx.beginPath(); ctx.fillStyle = '#215d5c'; ctx.arc(x(u),y(v),4,0,2*Math.PI); ctx.fill();
      }
      ctx.fillStyle = '#143b43'; ctx.fillText(person.actor_id, x(a)+9, y(b)-6);
    }
  }
  function render(force = false, time = video.currentTime) {
    get('inspect').hidden = step === 'sim';
    if (step === 'sim' || !data) return;
    const index = Math.min(data.frames.length-1, Math.max(0, Math.floor(time*data.fps + 0.00001)));
    if (!force && index === frame) return;
    frame = index;
    const people = data.frames[index];
    get('frame').textContent = `Bild ${index+1} / ${data.frames.length} · ${de(index/data.fps)} s`;
    get('scrub').value = index;
    const [w,h] = data.sizes[camera];
    get('boxes').replaceChildren();
    for (const person of people) {
      if (step === 'yolo' && !get('show-reference').checked) break;
      const box = person.boxes[camera];
      if (!box) continue;
      const [l,t,r,b] = box;
      const mark = element('span'); mark.className = 'personbox';
      Object.assign(mark.style, {left:`${100*l/w}%`, top:`${100*t/h}%`, width:`${100*(r-l)/w}%`, height:`${100*(b-t)/h}%`});
      mark.append(element('b', person.actor_id)); get('boxes').append(mark);
    }
    let result;
    if (step === 'yolo') {
      const detections = data.yolo?.frames[camera]?.[index];
      for (const [x0,y0,x1,y1,score] of detections || []) {
        const box = element('span'); box.className = 'personbox prediction';
        Object.assign(box.style, {left:`${100*x0/w}%`,top:`${100*y0/h}%`,width:`${100*(x1-x0)/w}%`,height:`${100*(y1-y0)/h}%`});
        box.append(element('b', `${Math.round(score*100)} %`)); get('boxes').append(box);
      }
      result = element('div');
      result.append(element('p', detections ? `${detections.length} Personenboxen von YOLOX · ${people.filter(p=>p.boxes[camera]).length} sichtbare Referenzboxen · Score-Schwelle ${de(data.yolo.threshold)} · Treffer je Renderer unter „Auswertung“.` : 'Für diesen Clip fehlt der YOLO-Lauf.'));
      const tracks = data.yolo?.tracks?.[camera]?.[index] || [];
      if (tracks.length) result.append(table(['Track dieser Kamera','Status','Letzter Score'],tracks.map(t=>[`T${t.id}`, t.state==='lost' ? `${t.frames_lost} Bilder ohne Treffer` : 'Im Bild', de(t.score)])));
    } else if (step === 'labels') {
      result = table(['ID','Klasse im Simulator','Bewegung','Sichtbar in'], people.map(p => [p.actor_id,labels[p.label],p.motion,Object.keys(p.boxes).filter(cam => p.boxes[cam]).join(' · ') || 'Verdeckt']));
    } else if (step === 'map') {
      drawMap(people);
      result = table(['ID','Abstand zum Turm','Lagefehler'], people.map(p => [p.actor_id,p.status === 'ok' ? de(p.range_m)+' m' : 'Zu wenige Ansichten', p.status === 'ok' ? de(p.error_xy_m)+' m' : '–']));
    } else if (data.scores.length) {
      result = table(['ID','Simulation','Vorhersage C-M','Modellscore'], people.map(p => {
        const scores = data.scores[index]?.[p.actor_id];
        if (!scores) return [p.actor_id,labels[p.label],'Kein Bildscore','–'];
        const best = Math.max(...scores);
        return [p.actor_id,labels[p.label],labels[data.score_labels[scores.indexOf(best)]],de(best*100,1)+' %'];
      }));
    } else {
      result = element('p','Für dieses Bild liegen keine gespeicherten Klassifikationsscores vor. Wähle eine der acht Pilotepisoden.');
    }
    get('readout').replaceChildren(result);
  }
  function setStep(next) {
    step = next;
    get('boxes').replaceChildren();
    document.querySelectorAll('[data-step]').forEach(button => button.setAttribute('aria-pressed', String(button.dataset.step === step)));
    get('step-title').textContent = titles[step] || '';
    get('step-desc').textContent = descriptions[step] || '';
    get('plot').hidden = step !== 'map';
    get('reference-toggle').hidden = step !== 'yolo';
    get('view-all-scores').hidden = step !== 'model';
    render(true);
  }
  for (const button of document.querySelectorAll('[data-step]')) button.onclick = () => setStep(button.dataset.step);
  get('show-reference').onchange = () => render(true);
  get('view-all-scores').onclick = () => {
    if (!data?.scores.length) return;
    const scores = data.scores[frame] || {};
    const rows = Object.entries(scores).map(([id,probs])=>[id,...probs.map(p=>de(100*p,1)+' %')]);
    const labels = data.score_labels;
    get('readout').append(table(['ID',...labels],rows));
  };
  get('scrub').oninput = () => { if (data) { video.pause(); video.currentTime = Number(get('scrub').value)/data.fps; render(true); } };
  video.addEventListener('seeked', () => render(true));
  if (video.requestVideoFrameCallback) {
    const draw = (_,meta) => {render(false, meta.mediaTime); video.requestVideoFrameCallback(draw);};
    video.requestVideoFrameCallback(draw);
  } else video.addEventListener('timeupdate', () => render());
  function cameraNameSync() { get('step-desc').textContent = step==='yolo' && !data?.yolo ? descriptions.yolo+' · YOLO-Lauf für diese Szene noch nicht vorhanden.' : descriptions[step] || ''; }
  async function load(scene) {
    if (sceneId === scene.id && data) { render(true); return; }
    sceneId = scene.id; data = undefined; frame = -1;
    get('boxes').replaceChildren(); get('readout').textContent = 'Bilddaten werden geladen …'; get('frame').textContent = '';
    try {
      const response = await fetch(`media/${encodeURIComponent(scene.id)}/pipeline.json`);
      if (!response.ok) throw Error();
      const loaded = await response.json();
      if (sceneId !== scene.id) return;
      data = loaded; get('scrub').max = data.frames.length-1; cameraNameSync(); render(true);
    } catch { if (sceneId === scene.id) get('readout').textContent = 'Bilddaten konnten nicht geladen werden.'; }
  }
  function overview(catalog) {
    if (catalog.detection_counts) {
      const counts = Object.entries(catalog.detection_counts).map(([kind,[hits,predictions,truth]]) => [kind==='preview'?'Rastervorschau':'Blender',hits,predictions,truth,truth?de(100*hits/truth,1)+' %':'–']);
      get('metrics').append(element('h3','YOLOX · Referenzvergleich auf synthetischen Boxen (IoU ≥ 0,5)'),element('p','Dies ist eine vorläufige Demo-Prüfung, keine unabhängige Testmessung. Die 24-Bild-Vorschauen nutzen einen anderen Renderer als die Blender-Pilotvideos; Verdeckungen und Szenen sind nicht gleich verteilt.'),table(['Renderer','Treffer','YOLO-Vorhersagen','Simulationsboxen','Treffer/Referenz'],counts));
    }
    get('metrics').append(element('h3','Klassifikation'),table(['Modell','Eingabe','Val · Macro-F1','Test · Macro-F1'], catalog.metrics.map(m => [m.name,m.unit,de(m.val,3),de(m.test,3)])));
  }
  return {load, overview};
})();
