const byId = id => document.getElementById(id);
const [episode, camera, variant, actor, video, overlay, series] = ['episode','camera','variant','actor','video','overlay','series'].map(byId);
let meta, frames, scores, generation = 0;
const error = message => { byId('error').hidden = !message; byId('error').textContent = message || ''; };
async function get(url) {
  const response = await fetch(url);
  const json = await response.json();
  if (!response.ok) throw new Error(json.error || `HTTP ${response.status}`);
  return json;
}
function options(el, values) { el.replaceChildren(...values.map(v => new Option(v, v))); }
function route(action) { return `/api/episodes/${encodeURIComponent(episode.value)}/${action}`; }
async function openEpisode() {
  const token = ++generation;
  try {
    error();
    const [m, f, s] = await Promise.all(['meta','labels','scores'].map(key => get(route(key))));
    if (token !== generation) return;
    [meta, frames, scores] = [m, f.frames, s.scores];
    options(camera, Object.keys(meta.cameras)); camera.value='C-M';
    options(actor, frames[0].actors.map(a => a.actor_id));
    loadVideo(false);
  } catch (e) { if (token === generation) error(e.message); }
}
function loadVideo(keep = true) {
  if (!meta) return;
  const time = keep ? video.currentTime : 0;
  video.pause();
  video.src = route(`video/${camera.value}/${variant.value}`);
  video.onloadedmetadata = () => { video.currentTime = Math.min(time, video.duration); draw(); };
  byId('meta').textContent = `Seed ${meta.seed} · ${meta.blender} / ${meta.engine} · ${meta.config.fps} FPS`;
  draw();
}
function chart(index) {
  const ctx = series.getContext('2d'), w=series.width, h=series.height, offset=8;
  const rows = frames.map(row => row.actors.find(a=>a.actor_id===actor.value));
  const depths=rows.map(a=>a.head_water_offset_m), scale = Math.max(.15,...depths.map(Math.abs));
  const x = i=>offset+(w-2*offset)*i/Math.max(1,rows.length-1);
  ctx.clearRect(0,0,w,h);
  ctx.fillStyle='#74e591';
  rows.forEach((a,i)=>{ if(a.views[camera.value].visible) ctx.fillRect(x(i),14,Math.max(2,(w-2*offset)/rows.length),9); });
  ctx.strokeStyle='#42616f'; ctx.beginPath(); ctx.moveTo(0,88);ctx.lineTo(w,88);ctx.stroke();
  ctx.strokeStyle='#74cbff';ctx.lineWidth=2;ctx.beginPath();
  depths.forEach((z,i)=>{ const y=88-47*z/scale; if(i===0)ctx.moveTo(x(i),y);else ctx.lineTo(x(i),y); });ctx.stroke();
  ctx.strokeStyle='#ededed';ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(x(index),0);ctx.lineTo(x(index),h);ctx.stroke();
}
function draw(mediaTime=video.currentTime) {
  if (!frames || !camera.value) return;
  const i = Math.min(frames.length-1, Math.max(0, Math.floor(mediaTime * meta.config.fps + 1e-4)));
  const frame = frames[i], a=frame.actors.find(v=>v.actor_id===actor.value), view=a.views[camera.value];
  overlay.width=meta.config.width; overlay.height=meta.config.height;
  const ctx=overlay.getContext('2d');
  if (variant.value!=='overlay') for(const track of frame.actors) {
    const box=track.views[camera.value].bbox_xyxy_px;
    if(!box)continue;
    const [x,y,r,b]=box;
    ctx.strokeStyle=track.actor_id===a.actor_id ? '#75f5a9' : '#81b4ce';ctx.lineWidth=1.3;
    ctx.strokeRect(x,y,r-x,b-y);ctx.fillStyle=ctx.strokeStyle;ctx.font='9px sans-serif';ctx.fillText(track.actor_id,x,Math.max(9,y-2));
  }
  byId('truth').textContent=`${a.actor_id} · ${a.label} · ${view.visible?'sichtbar':view.visibility} · ${frame.timestamp_s.toFixed(3)} s · [${a.world_xyz_gt.map(x=>x.toFixed(2)).join(', ')}] m`;
  const prediction=scores.find(p=>p.actor_id===a.actor_id && p.camera===camera.value && i>=p.start && i<p.start+p.frames);
  byId('score').textContent=prediction ? `${prediction.prediction} · ${(Math.max(...prediction.scores)*100).toFixed(1)} % · ${prediction.split}` : 'Kein gespeicherter Score für diesen Clip.';
  chart(i);
}
episode.addEventListener('change',openEpisode);
[camera,variant].forEach(el=>el.addEventListener('change',()=>loadVideo()));
actor.addEventListener('change',()=>draw());
video.addEventListener('seeked',()=>draw());
video.addEventListener('error',()=>error('Video konnte nicht geladen werden. Prüfe die Episodenartefakte.'));
if (video.requestVideoFrameCallback) {
  const tick=(_now, info)=>{ draw(info.mediaTime); video.requestVideoFrameCallback(tick); };
  video.requestVideoFrameCallback(tick);
} else video.addEventListener('timeupdate',()=>draw());
try {
  const {episodes}=await get('/api/episodes');
  options(episode,episodes);
  if(episodes.length) await openEpisode(); else error('Keine Episode gefunden. Zuerst eine Demo oder einen Pilot rendern.');
} catch(e) { error(e.message); }
