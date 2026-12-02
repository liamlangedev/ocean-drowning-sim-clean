'use strict';
const $ = id => document.getElementById(id);
const video = document.querySelector('video');
const clock = seconds => Number(seconds).toLocaleString('de-DE', {minimumFractionDigits:2,maximumFractionDigits:2}) + ' s';
const label = {seen:'Gesehen',dismissed:'Verworfen'};
let data, selected, stopped = false;
function node(tag,text) {
  const el=document.createElement(tag);
  if (text !== undefined) el.textContent=text;
  return el;
}
function button(text,fn) {const b=node('button',text);b.type='button';b.addEventListener('click',fn);return b;}
function frameAt(t) {
  let lo=0, hi=data.frames.length;
  while (lo<hi) {const mid=(lo+hi)>>>1;if(data.frames[mid].t<=t+.000001) lo=mid+1;else hi=mid;}
  return data.frames[Math.max(0,lo-1)];
}
function mark(box,text,css='') {
  const [w,h]=data.size, [a,b,c,d]=box;
  const x0=Math.max(0,a),y0=Math.max(0,b),x1=Math.min(w,c),y1=Math.min(h,d);
  if(x1<=x0||y1<=y0) return;
  const el=node('div');el.className='mark '+css;
  Object.assign(el.style,{left:`${100*x0/w}%`,top:`${100*y0/h}%`,width:`${100*(x1-x0)/w}%`,height:`${100*(y1-y0)/h}%`});
  if(text) el.append(node('span',text));
  $('overlay').append(el);
}
function draw(time=video.currentTime) {
  $('overlay').replaceChildren();
  if(!data||stopped) return;
  $('time').textContent=clock(time);$('seek').value=time;
  const frame=frameAt(time);
  const active=frame?.tracks.filter(t=>t.state==='confirmed')||[];
  if($('zone').checked){const [w,h]=data.size;mark(data.zone.map((v,i)=>v*(i%2?h:w)),'','zone');}
  for(const t of active) mark(t.box,`#${t.id}`);
  if(selected && Math.abs(time-selected.last_seen_s)<.02) mark(selected.box,`Zuletzt #${selected.track_id}`,'last');
  $('ntracks').textContent=`${active.length} sichtbare Spuren`;
}
function fail(text) {
  stopped=true;video.pause();$('status').textContent='Technischer Fehler';
  $('fault').hidden=false;$('fault').textContent=text;
  $('play').disabled=$('seek').disabled=true;
  $('overlay').replaceChildren();$('events').replaceChildren();$('count').textContent='–';$('ntracks').textContent='–';
}
async function markAction(event,action,buttons,message) {
  buttons.forEach(b=>b.disabled=true);
  try{
    const response=await fetch('/api/actions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({event_id:event.id,action})});
    const result=await response.json();
    if(!response.ok) throw Error(result.error);
    data.actions.push(result);renderEvents();
  }catch(err){message.textContent=err.message||'Aktion konnte nicht gespeichert werden';buttons.forEach(b=>b.disabled=false);}
}
function renderEvents() {
  if(stopped) return;
  const actions=new Map(data.actions.map(a=>[a.event_id,a]));
  $('count').textContent=`${data.events.filter(e=>!actions.has(e.id)).length} offen`;
  $('events').replaceChildren();
  if(!data.events.length) $('events').append(node('p','Keine Spurverlust-Hinweise in dieser Aufnahme.'));
  for(const event of data.events){
    const item=node('article');item.className='item';
    const action=actions.get(event.id);
    if(action) item.dataset.status='closed';
    item.append(node('h3',`Bitte prüfen · Spur #${event.track_id}`));
    item.append(node('p',`${clock(event.raised_s)} · Spur seit ${clock(event.missing_s)} nicht sichtbar.` + (event.reacquired_s===null?'':` Wiedererfasst bei ${clock(event.reacquired_s)}.`)));
    const img=node('img');img.loading='lazy';img.alt='Letzter bekannter Bildausschnitt';img.src=`/snapshot/${event.id}`;item.append(img);
    const buttons=node('div');buttons.className='buttons';
    buttons.append(button('Ansehen',()=>{selected=event;video.pause();video.currentTime=event.last_seen_s;draw();video.scrollIntoView({block:'nearest'});}));
    if(action){buttons.append(node('span',label[action.action]));}
    else{
      const message=node('p');message.setAttribute('role','status');
      const seen=button('Gesehen',()=>markAction(event,'seen',[seen,dismiss],message));
      const dismiss=button('Verwerfen',()=>markAction(event,'dismissed',[seen,dismiss],message));
      buttons.append(seen,dismiss);item.append(message);
    }
    item.append(buttons);$('events').append(item);
  }
  $('log').replaceChildren(...data.actions.map(a=>node('li',`Spur #${a.track_id} · ${label[a.action]} · ${new Date(a.at).toLocaleString('de-DE')}`)));
  if(!data.actions.length) $('log').append(node('li','Noch keine Entscheidungen protokolliert.'));
}
async function init(){
  const response=await fetch('/api/review');if(!response.ok) throw Error();
  data=await response.json();$('source').textContent=data.source;
  if(data.synthetic) $('mode').textContent='Simulation · MP4-Replay';
  $('threshold').textContent=`Hinweisschwelle: ${clock(data.hint_after_s)}`;
  if(data.status!=='complete'){fail(data.detail);return;}
  $('status').textContent='Replay bereit';
  video.src='/video';renderEvents();
  const timer=setInterval(async()=>{
    if(stopped){clearInterval(timer);return;}
    try{
      const response=await fetch('/api/status',{signal:AbortSignal.timeout(3000)});
      if(!response.ok) throw Error();
      const state=await response.json();
      if(state.status!=='complete') fail(state.detail);
    }catch{fail('Verbindung zur lokalen Konsole unterbrochen. Seite zum Wiederverbinden neu laden.');}
  },3500);
}
$('seek').oninput=()=>{selected=null;video.currentTime=Number($('seek').value);draw();};
$('zone').onchange=()=>draw();
$('play').onclick=()=>{if(video.paused){if(video.ended)video.currentTime=0;video.play().catch(()=>fail('Die Aufnahme kann nicht abgespielt werden.'));}else video.pause();};
video.onplay=()=>{$('play').textContent='Ⅱ';$('play').ariaLabel='Pause';};
video.onpause=()=>{$('play').textContent='▶';$('play').ariaLabel='Abspielen';};
video.onloadedmetadata=()=>{$('seek').max=video.duration;draw();};
video.onseeked=()=>draw();video.ontimeupdate=()=>draw();
video.onerror=()=>fail('Video nicht verfügbar oder Dekodierung fehlgeschlagen.');
if(video.requestVideoFrameCallback){const tick=(_,frame)=>{draw(frame.mediaTime);video.requestVideoFrameCallback(tick);};video.requestVideoFrameCallback(tick);}
init().catch(()=>fail('Die lokale Auswertung konnte nicht geladen werden.'));
