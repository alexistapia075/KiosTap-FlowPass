/* KiosTap + FlowPass V4 · short original feedback tones, success-only events.
   No external audio files, no sensitive data, no network calls. */
(()=>{'use strict';
// V46: admin surfaces have no order sounds; a floating sound control blocks the toolbar.
if(!document.body || !document.body.dataset.ktSurface || document.body.dataset.ktSurface==='business-control')return;
const KEY='kiostap-ui-sounds-v4';
let enabled=true;
try {enabled=localStorage.getItem(KEY)!=='off';}catch{}
let audio=null, resumePromise=null, last=new Map();
const Ctor=window.AudioContext||window.webkitAudioContext;
function getContext(){
 if(!Ctor)return null;
 if(!audio)try{audio=new Ctor()}catch{return null}
 return audio;
}
function unlock(){
 if(!enabled)return Promise.resolve(false);
 const a=getContext();if(!a)return Promise.resolve(false);
 if(a.state==='running')return Promise.resolve(true);
 if(!resumePromise){
  // Resume is invoked inside pointerdown / keydown to satisfy Safari's gesture requirement.
  try{resumePromise=Promise.resolve(a.resume()).then(()=>a.state==='running',()=>false)
    .finally(()=>{resumePromise=null})}catch{return Promise.resolve(false)}
 }
 return resumePromise;
}
// Unlock early; the action's handler may finish before AudioContext.resume resolves.
document.addEventListener('pointerdown',unlock,{capture:true,passive:true});
document.addEventListener('keydown',unlock,{capture:true,passive:true});
const patterns={
 cart:[[660,0,.045],[830,.055,.06]],
 order:[[523,0,.10],[659,.095,.115],[784,.21,.16]],
 charge:[[659,0,.085],[880,.09,.11],[1047,.205,.19]],
 ready:[[587,0,.075],[784,.10,.14]],
 booking:[[587,0,.085],[740,.095,.10],[880,.22,.15]],
 ticket:[[494,0,.09],[659,.13,.13]],
};
function playReady(type,a){
 const notes=patterns[type];if(!notes||a.state!=='running'||!enabled||document.hidden)return false;
 const start=a.currentTime+.012;
 for(const [freq,offset,duration] of notes){
  const osc=a.createOscillator(),gain=a.createGain();
  osc.type='sine';osc.frequency.setValueAtTime(freq,start+offset);
  gain.gain.setValueAtTime(.0001,start+offset);
  // The cart cue is quiet but audible on mobile speakers.
  gain.gain.exponentialRampToValueAtTime(type==='cart'?.045:.042,start+offset+.015);
  gain.gain.exponentialRampToValueAtTime(.0001,start+offset+duration+.065);
  osc.connect(gain);gain.connect(a.destination);
  osc.start(start+offset);osc.stop(start+offset+duration+.08);
  osc.addEventListener('ended',()=>{osc.disconnect();gain.disconnect()},{once:true});
 }
 return true;
}
function play(type){
 if(!enabled||document.hidden||!patterns[type])return false;
 const a=getContext();if(!a)return false;
 if(a.state==='running')return playReady(type,a);
 // An already-completed action must not lose its cue while Safari resumes audio.
 unlock().then(ok=>{if(ok)playReady(type,a)}).catch(()=>{});
 return true;
}
function emit(type,reference=''){
 if(!patterns[type]||!enabled)return false;
 // Multiple distinct cart additions may occur in less than a second.
 if(type!=='cart'){
  const k=type+':'+String(reference||'');const now=performance.now();
  if((last.get(k)||-Infinity)+1000>now)return false;
  last.set(k,now);
  if(last.size>80){for(const [key,time] of last){if(now-time>30000)last.delete(key)}}
 }
 return play(type);
}
function updateButton(){
 let b=document.getElementById('kt-v4-sound-toggle');
 if(!b){b=document.createElement('button');b.type='button';b.id='kt-v4-sound-toggle';b.className='kt-v4-audio';b.addEventListener('click',()=>{
   enabled=!enabled;
   try{localStorage.setItem(KEY,enabled?'on':'off')}catch{}
   if(enabled){unlock().then(ok=>{if(ok)play('cart')})}
   updateButton();
 });(document.body.dataset.ktSurface==='booking'?document.querySelector('.nav')||document.body:document.body).append(b)}
 b.setAttribute('aria-pressed',String(enabled));
 b.setAttribute('aria-label',enabled?'Silenciar los sonidos de KiosTap':'Activar los sonidos de KiosTap');
 b.setAttribute('title',enabled?'Sonidos activados; pulsar para silenciar':'Sonidos silenciados; pulsar para activar');
 b.innerHTML='<span class="kt-v4-icon" aria-hidden="true">'+(window.KiosTapIcons?.svg?.(enabled?'volume-2':'volume-x',22)||'<svg class="kt-ui-icon" viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="1.85"><path d="M11 5 6 9H3v6h3l5 4V5"/></svg>')+'</span><span class="kt-v4-label">'+(enabled?'Sonido activado':'Sonido apagado')+'</span>';
}
window.KiosTapSound=Object.freeze({emit,play,enabled:()=>enabled});
updateButton();
/* V23: One sound control, positioned IN the current toolbar, not over
   cards, fields, POS checkout or bottom navigation. The KiosTap shell
   re-renders its header on every screen change, so retain and reattach
   the same node rather than creating duplicate buttons. */
const liveSoundButton=document.getElementById('kt-v4-sound-toggle');
function soundToolbar(){
 const surface=document.body.dataset.ktSurface;
 if(surface==='flowpass-operator')return document.querySelector('body.fp-ui-v34 .fp34-sound-slot')||document.querySelector('.fp22-topbar-actions');
 if(surface==='operator'){
  if(document.body.classList.contains('kt-simple-v32')){
   const host=document.querySelector('.kt39-sound-slot');
   if(host)return host;
  }
  return document.querySelector('#app > .kt-integrated-shell .topbar-actions')
   ||document.querySelector('.shell > .header');
 }
 if(surface==='customer-order')return document.querySelector('.kt51-top-actions')||document.querySelector('.kt-guest-top');
  if(surface==='queue-display')return document.querySelector('.kt65-board-sound-slot');
 return null;
}
function moveSoundControl(){
 if(!liveSoundButton)return;
 const target=soundToolbar();
 if(target){
  if(liveSoundButton.parentElement!==target)target.appendChild(liveSoundButton);
  liveSoundButton.classList.add('kt-v23-toolbar-sound');
 }else{
  if(!liveSoundButton.isConnected)document.body.appendChild(liveSoundButton);
  liveSoundButton.classList.remove('kt-v23-toolbar-sound');
 }
}
let moveScheduled=false;
const soundObserver=new MutationObserver(()=>{
 if(moveScheduled)return;
 moveScheduled=true;
 requestAnimationFrame(()=>{moveScheduled=false;moveSoundControl()});
});
soundObserver.observe(document.body,{childList:true,subtree:true});
moveSoundControl();
})();
