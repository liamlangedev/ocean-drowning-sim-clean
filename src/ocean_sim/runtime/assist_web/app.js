const byId = (id) => document.getElementById(id);
const error = (message = '') => { byId('error').hidden = !message; byId('error').textContent = message; };
async function get(path) {
  const response = await fetch(path, { cache: 'no-store' });
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || `HTTP ${response.status}`);
  return value;
}
function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function eventCard(event) {
  const kind = event.type === 'model_observation' ? 'model' : event.type.includes('error') ? 'technical' : 'track';
  const card = el('article', undefined, `event event--${kind}`);
  const title = event.type === 'model_observation' ? `Modellbeobachtung · ${event.label || 'Score'}` :
    event.type === 'camera_error' ? `Technischer Fehler · ${event.camera || 'Kamera'}` :
      event.type === 'track_lost' ? `Trackverlust · ${event.camera} #${event.track_id}` :
        event.type === 'track_reappeared' ? `Track wieder sichtbar · ${event.camera} #${event.track_id}` : event.type;
  card.append(el('h3', title));
  const details = [];
  if (event.type === 'model_observation') {
    details.push(`Score ${(Number(event.score) * 100).toFixed(1)} %`, `Kamera ${event.camera}`, `lokaler Track ${event.track_id}`,
      `Frames ${(event.frame_indices || []).join(', ')}`, `Zeit ${event.start_s}–${event.end_s} s`);
    if (event.evidence?.temporal_semantics) details.push(`Verfahren: ${event.evidence.temporal_semantics}`);
  } else if (event.type === 'track_lost') {
    details.push(`zuletzt gesehen ${event.last_seen_s} s`, `fehlend ${event.duration_s} s`, event.reason);
  } else details.push(event.reason || event.closes_event_type || `Zeit ${event.timestamp_s} s`);
  details.forEach((line) => card.append(el('p', line, 'mono small')));
  const id = event.event_id;
  if (id) {
    const form = el('form', undefined, 'stack');
    const note = document.createElement('input'); note.type = 'text'; note.name = 'comment'; note.maxLength = 1000; note.placeholder = 'Notiz (optional)'; note.className = 'input';
    const actions = el('div', undefined, 'row');
    for (const [value, label] of [['seen', 'Gesehen'], ['deployed', 'Eingesetzt'], ['dismissed', 'Verworfen']]) {
      const button = el('button', label, 'button button--secondary'); button.type = 'submit'; button.name = 'action'; button.value = value; actions.append(button);
    }
    form.append(note, actions);
    form.addEventListener('submit', async (e) => {
      e.preventDefault(); const action = e.submitter?.value;
      try {
        const response = await fetch('/api/decisions', { method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ event_id: id, action, comment: note.value }) });
        const payload = await response.json(); if (!response.ok) throw new Error(payload.error || `HTTP ${response.status}`);
        await load();
      } catch (err) { error(err.message); }
    });
    card.append(form);
  }
  return card;
}
function mapFrame(row) {
  const svg = byId('map');
  svg.replaceChildren();
  const world = row.frame?.world || [];
  const bg = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
  bg.setAttribute('x','0'); bg.setAttribute('y','0'); bg.setAttribute('width','360'); bg.setAttribute('height','240');
  bg.setAttribute('fill','var(--c-surface-2)'); svg.append(bg);
  let visibleCount = 0;
  world.forEach((person) => {
    const pos = person.position;
    if (!pos || pos.status !== 'ok' || !Array.isArray(pos.xyz_m)) return;
    const [x,y] = pos.xyz_m;
    if (!Number.isFinite(x) || !Number.isFinite(y)) return;
    const cx = Math.max(12, Math.min(348, 180 + x * 18));
    const cy = Math.max(12, Math.min(228, 120 - y * 18));
    const circle = document.createElementNS('http://www.w3.org/2000/svg', 'circle');
    circle.setAttribute('cx',String(cx)); circle.setAttribute('cy',String(cy)); circle.setAttribute('r','7'); circle.setAttribute('fill','var(--c-accent)');
    svg.append(circle);
    const label = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    label.setAttribute('x',String(cx + 10)); label.setAttribute('y',String(cy + 4)); label.setAttribute('fill','var(--c-text)');
    label.textContent = `ID ${person.world_id}`; svg.append(label);
    visibleCount++;
  });
  if (visibleCount === 0) {
    const text = document.createElementNS('http://www.w3.org/2000/svg', 'text');
    text.setAttribute('x','16'); text.setAttribute('y','32'); text.setAttribute('fill','var(--c-text-muted)'); text.textContent = 'Keine gültige Position'; svg.append(text);
  }
}
async function load() {
  try {
    error();
    const [run, events, decisions, frames] = await Promise.all(['/api/run','/api/events','/api/decisions','/api/frames'].map(get));
    byId('run-status').textContent = run.run?.status || 'Status unbekannt';
    byId('run').textContent = JSON.stringify(run.run, null, 2);
    const list = byId('events'); list.replaceChildren();
    events.events.forEach((event) => list.append(eventCard(event)));
    if (!events.events.length) list.append(el('p', 'Noch keine Ereignisse.', 'muted'));
    const decisionList = byId('decisions'); decisionList.replaceChildren();
    decisions.decisions.forEach((d) => decisionList.append(el('p', `${d.timestamp_utc} · ${d.event_id} · ${d.action}${d.comment ? ` — ${d.comment}` : ''}`, 'mono small')));
    if (!decisions.decisions.length) decisionList.append(el('p', 'Noch keine Entscheidung protokolliert.', 'muted'));
    if (frames.frames.length) mapFrame(frames.frames.at(-1));
  } catch (err) { error(err.message); }
}
load();
setInterval(load, 5000);
