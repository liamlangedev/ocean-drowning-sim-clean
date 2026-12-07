'use strict';
/* Watch console: replay a local camera recording, review track-loss hints, log the human decision. */
const $ = (id) => document.getElementById(id);
const video = document.querySelector('video');
const actionLabels = { seen: 'Gesehen', dismissed: 'Verworfen' };
let data;
let selected;
let stopped = false;

function frameAt(time) {
  let lo = 0;
  let hi = data.frames.length;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (data.frames[mid].t <= time + 0.000001) lo = mid + 1;
    else hi = mid;
  }
  return data.frames[Math.max(0, lo - 1)];
}

function mark(box, text, variant) {
  const [w, h] = data.size;
  const [a, b, c, d] = box;
  const x0 = Math.max(0, a);
  const y0 = Math.max(0, b);
  const x1 = Math.min(w, c);
  const y1 = Math.min(h, d);
  if (x1 <= x0 || y1 <= y0) return;
  const node = SW.el('div', { class: `box ${variant}`, style: SW.boxStyle([x0, y0, x1, y1], w, h) });
  if (text) node.append(SW.el('span', { class: 'box__tag', text }));
  $('overlay').append(node);
}

function draw(time = video.currentTime) {
  $('overlay').replaceChildren();
  if (!data || stopped) return;
  $('time').textContent = SW.clock(time);
  $('seek').value = time;
  const frame = frameAt(time);
  const active = frame?.tracks.filter((track) => track.state === 'confirmed') || [];
  if ($('zone').checked) {
    const [w, h] = data.size;
    mark(data.zone.map((v, i) => v * (i % 2 ? h : w)), '', 'box--zone');
  }
  for (const track of active) mark(track.box, `#${track.id}`, 'box--detect');
  if (selected && Math.abs(time - selected.last_seen_s) < 0.02) {
    mark(selected.box, `Zuletzt #${selected.track_id}`, 'box--lost');
  }
  $('ntracks').textContent = `${active.length} sichtbare Spuren`;
}

function setStatus(text, variant) {
  const status = $('status');
  status.textContent = text;
  status.className = variant ? `badge badge--${variant}` : 'badge';
}

function fail(text) {
  stopped = true;
  video.pause();
  setStatus('Technischer Fehler', 'danger');
  $('fault').hidden = false;
  $('fault').textContent = text;
  $('play').disabled = $('seek').disabled = true;
  $('overlay').replaceChildren();
  $('events').replaceChildren(SW.el('div', { class: 'empty' }, SW.el('p', { class: 'empty__title', text: 'Keine Auswertung verfügbar' }), SW.el('p', { text: 'Die Aufzeichnung konnte nicht verarbeitet werden.' })));
  $('count').textContent = '–';
  $('ntracks').textContent = '–';
}

async function markAction(event, action, buttons, message) {
  buttons.forEach((button) => (button.disabled = true));
  try {
    const response = await fetch('/api/actions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ event_id: event.id, action }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error);
    data.actions.push(result);
    renderEvents();
  } catch (error) {
    message.textContent = error.message || 'Aktion konnte nicht gespeichert werden';
    buttons.forEach((button) => (button.disabled = false));
  }
}

function eventCard(event, action) {
  const item = SW.el('article', { class: 'event' });
  if (action) item.dataset.status = 'closed';
  item.append(
    SW.el('h3', { class: 'event__title', text: `Bitte prüfen · Spur #${event.track_id}` }),
    SW.el('p', {
      class: 'event__meta',
      text:
        `${SW.clock(event.raised_s)} · Spur seit ${SW.clock(event.missing_s)} nicht sichtbar.` +
        (event.reacquired_s === null ? '' : ` Wiedererfasst bei ${SW.clock(event.reacquired_s)}.`),
    }),
    SW.el('img', { loading: 'lazy', alt: 'Letzter bekannter Bildausschnitt', src: `/snapshot/${event.id}` }),
  );
  const actions = SW.el('div', { class: 'event__actions' });
  actions.append(
    SW.el('button', {
      class: 'btn btn--sm',
      type: 'button',
      text: 'Ansehen',
      onclick: () => {
        selected = event;
        video.pause();
        video.currentTime = event.last_seen_s;
        draw();
        video.scrollIntoView({ block: 'nearest' });
      },
    }),
  );
  if (action) {
    actions.append(SW.el('span', { class: `badge ${action.action === 'seen' ? 'badge--ok' : 'badge'}`, text: actionLabels[action.action] }));
  } else {
    const message = SW.el('p', { class: 'event__message', role: 'status' });
    const seen = SW.el('button', { class: 'btn btn--sm btn--primary', type: 'button', text: 'Gesehen' });
    const dismiss = SW.el('button', { class: 'btn btn--sm btn--danger', type: 'button', text: 'Verwerfen' });
    seen.addEventListener('click', () => markAction(event, 'seen', [seen, dismiss], message));
    dismiss.addEventListener('click', () => markAction(event, 'dismissed', [seen, dismiss], message));
    actions.append(seen, dismiss);
    item.append(message);
  }
  item.append(actions);
  return item;
}

function renderEvents() {
  if (stopped) return;
  const actions = new Map(data.actions.map((action) => [action.event_id, action]));
  const open = data.events.filter((event) => !actions.has(event.id)).length;
  $('count').textContent = `${open} offen`;
  $('count').className = open ? 'badge badge--warn' : 'badge badge--ok';
  $('events').replaceChildren();
  if (!data.events.length) {
    $('events').append(
      SW.el('div', { class: 'empty' }, SW.el('p', { class: 'empty__title', text: 'Keine Spurverlust-Hinweise' }), SW.el('p', { text: 'Das sagt nichts darüber aus, ob eine Notlage vorliegt.' })),
    );
  }
  for (const event of data.events) $('events').append(eventCard(event, actions.get(event.id)));
  $('log').replaceChildren(
    ...data.actions.map((action) =>
      SW.el('li', { text: `Spur #${action.track_id} · ${actionLabels[action.action]} · ${new Date(action.at).toLocaleString('de-DE')}` }),
    ),
  );
  if (!data.actions.length) $('log').append(SW.el('li', { text: 'Noch keine Entscheidungen protokolliert.' }));
}

async function init() {
  const response = await fetch('/api/review');
  if (!response.ok) throw new Error('Auswertung nicht verfügbar');
  data = await response.json();
  $('source').textContent = data.source;
  if (data.synthetic) $('mode').textContent = 'Simulation · MP4-Replay';
  $('threshold').textContent = `Zeitschwelle für Spurverlust: ${SW.clock(data.hint_after_s)}`;
  if (data.status !== 'complete') {
    fail(data.detail);
    return;
  }
  setStatus('Replay bereit', 'ok');
  video.src = '/video';
  renderEvents();
  const timer = setInterval(async () => {
    if (stopped) {
      clearInterval(timer);
      return;
    }
    try {
      const response = await fetch('/api/status', { signal: AbortSignal.timeout(3000) });
      if (!response.ok) throw new Error('Status nicht verfügbar');
      const state = await response.json();
      if (state.status !== 'complete') fail(state.detail);
    } catch {
      fail('Verbindung zur lokalen Konsole unterbrochen. Seite zum Wiederverbinden neu laden.');
    }
  }, 3500);
}

$('seek').addEventListener('input', () => {
  selected = null;
  video.currentTime = Number($('seek').value);
  draw();
});
$('zone').addEventListener('change', () => draw());
$('play').addEventListener('click', () => {
  if (video.paused) {
    if (video.ended) video.currentTime = 0;
    video.play().catch(() => fail('Die Aufnahme kann nicht abgespielt werden.'));
  } else {
    video.pause();
  }
});
video.addEventListener('play', () => {
  $('play').textContent = 'Ⅱ';
  $('play').ariaLabel = 'Pause';
});
video.addEventListener('pause', () => {
  $('play').textContent = '▶';
  $('play').ariaLabel = 'Abspielen';
});
video.addEventListener('loadedmetadata', () => {
  $('seek').max = video.duration;
  draw();
});
video.addEventListener('seeked', () => draw());
video.addEventListener('timeupdate', () => draw());
video.addEventListener('error', () => fail('Video nicht verfügbar oder Dekodierung fehlgeschlagen.'));
if (video.requestVideoFrameCallback) {
  const tick = (_, frame) => {
    draw(frame.mediaTime);
    video.requestVideoFrameCallback(tick);
  };
  video.requestVideoFrameCallback(tick);
}
init().catch(() => fail('Die lokale Auswertung konnte nicht geladen werden.'));
