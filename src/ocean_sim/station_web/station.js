'use strict';
const video = document.querySelector('video');
const cameraNames = {'C-L': 'Links', 'C-M': 'Mitte', 'C-R': 'Rechts'};
const labels = {swimming: 'Schwimmen', treading_safe: 'Wassertreten', active_drowning: 'Aktive Notlage', passive_drowning: 'Passive Notlage'};
let current, camera;
function element(tag, text) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}
function picture(src) {
  const image = new Image();
  image.src = src;
  image.alt = '';
  return image;
}
function select(scene, nextCamera) {
  const same = scene === current;
  const time = same ? video.currentTime : 0;
  const playing = same && !video.paused;
  current = scene;
  camera = nextCamera;
  const base = `media/${encodeURIComponent(scene.id)}/${camera}`;
  document.querySelector('#media-error').hidden = true;
  document.querySelector('#meta').textContent = `${scene.preview ? 'RASTERVORSCHAU' : 'BLENDER'} · SEED ${scene.seed}`;
  document.querySelector('#title').textContent = scene.title;
  video.onloadedmetadata = () => {
    video.currentTime = Math.min(time, video.duration);
    if (playing) video.play().catch(() => {});
  };
  video.poster = `${base}.jpg`;
  video.src = `${base}.mp4`;
  analysis.load(scene);
  for (const button of document.querySelectorAll('#views button')) button.setAttribute('aria-pressed', button.dataset.camera === camera);
  for (const button of document.querySelectorAll('#library button')) button.setAttribute('aria-pressed', button.dataset.id === scene.id);
}
async function init() {
  const response = await fetch('catalog.json');
  if (!response.ok) throw Error('Katalog fehlt');
  const catalog = await response.json();
  const {scenes, samples} = catalog;
  analysis.overview(catalog);
  for (const [id, name] of Object.entries(cameraNames)) {
    const button = element('button', name);
    button.dataset.camera = id;
    button.onclick = () => { if (camera !== id) select(current, id); };
    document.querySelector('#views').append(button);
  }
  for (const scene of scenes) {
    const button = element('button');
    button.dataset.id = scene.id;
    const title = element('strong', scene.title);
    button.append(picture(`media/${encodeURIComponent(scene.id)}/C-M.jpg`), title, element('small', `${scene.people ?? 4} Personen · ${scene.preview ? 'Rastervorschau' : 'Blender'} · ${scene.seconds.toLocaleString('de-DE')} s`));
    button.onclick = () => { select(scene, 'C-M'); document.querySelector('.viewer').scrollIntoView({block:'start'}); };
    document.querySelector('#library').append(button);
  }
  document.querySelector('#count').textContent = `${scenes.length} Szenen`;
  for (const sample of samples) {
    const figure = element('figure');
    figure.append(picture(`${encodeURIComponent(sample.label)}.jpg`), element('figcaption', `${labels[sample.label]} · ${sample.count} Bilder`));
    document.querySelector('#samples').append(figure);
  }
  select(scenes.find(scene => scene.id === 'demo-long') || scenes[0], 'C-M');
}
video.addEventListener('error', () => { document.querySelector('#media-error').hidden = false; });
document.addEventListener('DOMContentLoaded', () => init().catch(() => {
  const error = document.querySelector('#error');
  error.textContent = 'Die Szenen konnten nicht geladen werden. Bitte den vollständigen Demo-Ordner mit dem lokalen HTTP-Server öffnen.';
  error.hidden = false;
}));
