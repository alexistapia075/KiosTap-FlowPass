(()=>{
 const box=document.getElementById('install-client');
 if(!box||location.pathname==='/mi-local'||navigator.standalone||matchMedia('(display-mode: standalone)').matches)return;
 let promptEvent;
 const button=document.createElement('button'),tip=document.createElement('p');
 button.type='button';
 button.textContent='＋ Agrega nuestra app a la pantalla de inicio';
 button.style.cssText='width:100%;padding:12px 10px;background:#e7f6ec;border:1px solid #cae6d6;border-radius:14px;color:#105a46;font:600 14px system-ui;margin:8px 0;cursor:pointer;white-space:normal';
 tip.setAttribute('role','status');
 tip.hidden=true;
 box.append(button,tip);
 window.addEventListener('beforeinstallprompt',e=>{e.preventDefault();promptEvent=e});
 window.addEventListener('appinstalled',()=>box.remove());
 button.onclick=async()=>{
  if(promptEvent){
   const event=promptEvent;promptEvent=null;
   try{await event.prompt();if((await event.userChoice).outcome==='accepted')box.remove();return}catch{}
  }
  tip.hidden=!tip.hidden;
  tip.textContent=/iPhone|iPad|iPod/.test(navigator.userAgent)||navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1
   ?'Abre KiosTap en Safari. Toca Compartir, elige Agregar a inicio y confirma con Agregar.'
   :'En el menú del navegador elige Instalar KiosTap o Agregar a pantalla de inicio. En Safari para Mac, usa Archivo → Agregar al Dock.';
 };
 if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{});
})();
