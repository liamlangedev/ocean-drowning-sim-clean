'use strict';
/* Station demo: scene library, camera selection and playback state.
 * The frame-level analysis views live in pipeline.js and share `video`, `current` and `camera`.
 */
const video = document.querySelector('video');
const cameraNames = { 'C-L': 'Links', 'C-M': 'Mitte', 'C-R': 'Rechts' };
const labels = {
  swimming: 'Schwimmen',
  treading_safe: 'Wassertreten',
  active_drowning: 'Aktive Notlage',
  passive_drowning: 'Passive Notlage',
};
const view = (id) => document.getElementById(id);
let current, camera;

function select(scene, nextCamera) {
  const same = scene === current;
  const time = same ? video.currentTime : 0;
  const playing = same && !video.paused;
  current = scene;
  camera = nextCamera;
  const base = `media/${encodeURIComponent(scene.id)}/${camera}`;
  view('media-error').hidden = true;
  view('meta').textContent = `${scene.preview ? 'RASTERVORSCHAU' : 'BLENDER'} · SEED ${scene.seed}`;
  view('title').textContent = scene.title;
  video.onloadedmetadata = () => {
    video.currentTime = Math.min(time, video.duration);
    if (playing) video.play().catch(() => {});
  };
  video.poster = `${base}.jpg`;
  video.src = `${base}.mp4`;
  analysis.load(scene);
  SW.setPressed(view('views').querySelectorAll('button'), (button) => button.dataset.camera === camera);
  SW.setPressed(view('library').querySelectorAll('button'), (button) => button.dataset.id === scene.id);
}

function sceneTile(scene) {
  const meta = `${scene.people ?? 4} Personen · ${scene.preview ? 'Rastervorschau' : 'Blender'} · ${SW.fmt(scene.seconds)} s`;
  return SW.el(
    'button',
    {
      class: 'tile',
      type: 'button',
      dataset: { id: scene.id },
      'aria-pressed': 'false',
      onclick: () => {
        select(scene, 'C-M');
        document.querySelector('.viewer').scrollIntoView({ block: 'start' });
      },
    },
    SW.picture(`media/${encodeURIComponent(scene.id)}/C-M.jpg`, '', 'tile__image'),
    SW.el(
      'span',
      { class: 'tile__body' },
      SW.el('span', { class: 'tile__title', text: scene.title }),
      SW.el('span', { class: 'tile__meta', text: meta }),
    ),
  );
}

async function init() {
  const response = await fetch('catalog.json');
  if (!response.ok) throw new Error('Katalog fehlt');
  const catalog = await response.json();
  const { scenes, samples } = catalog;
  if (!scenes?.length) throw new Error('Keine Szenen im Katalog');
  analysis.overview(catalog);
  for (const [id, name] of Object.entries(cameraNames)) {
    view('views').append(
      SW.el('button', {
        class: 'segmented__btn',
        type: 'button',
        dataset: { camera: id },
        'aria-pressed': 'false',
        text: name,
        onclick: () => {
          if (camera !== id) select(current, id);
        },
      }),
    );
  }
  for (const scene of scenes) view('library').append(sceneTile(scene));
  view('count').textContent = `${scenes.length} Szenen`;
  for (const sample of samples) {
    view('samples').append(
      SW.el(
        'figure',
        {},
        SW.picture(`${encodeURIComponent(sample.label)}.jpg`, '', 'samples__image'),
        SW.el('figcaption', { text: `${labels[sample.label]} · ${sample.count} Bilder` }),
      ),
    );
  }
  select(scenes.find((scene) => scene.id === 'demo-long') || scenes[0], 'C-M');
}

video.addEventListener('error', () => {
  view('media-error').hidden = false;
});

document.addEventListener('DOMContentLoaded', () =>
  init().catch(() => {
    const error = view('error');
    error.textContent =
      'Die Szenen konnten nicht geladen werden. Bitte den vollständigen Demo-Ordner mit dem lokalen HTTP-Server öffnen.';
    error.hidden = false;
  }),
);
