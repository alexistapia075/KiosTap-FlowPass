(()=>{'use strict';
let current;
const pending=new Map();
async function apply(shop,proof){
 const k=shop+':'+proof.kind+':'+proof.receipt;
 if(!pending.has(k))pending.set(k,(async()=>{
  const r=await fetch('/api/club/'+encodeURIComponent(shop)+'/receipt',{method:'POST',headers:{'Content-Type':'application/json','X-KT-Client':'1'},body:JSON.stringify(proof)});
  const data=await r.json();
  if(!r.ok){pending.delete(k);throw Error(typeof data.detail==='string'?data.detail:'Vuelve a intentar en un momento.')}
  return data
 })().catch(e=>{pending.delete(k);throw e}));
 return pending.get(k)
}
class ClubLink extends HTMLElement {
 connectedCallback(){
  if(this.shadowRoot)return;
  const shop=location.pathname==='/menu-preview'?new URLSearchParams(location.search).get('shop'):decodeURIComponent(location.pathname.split('/').filter(Boolean).pop()||'');
  current??=fetch('/api/loyalty/'+encodeURIComponent(shop),{cache:'no-store'}).then(r=>r.ok?r.json():null).catch(()=>null);
  current.then(async info=>{
   if(!info?.program||!this.isConnected||this.shadowRoot)return;
   const root=this.attachShadow({mode:'open'});
   root.innerHTML='<style>:host{display:block;margin:12px auto;font:15px/1.45 system-ui}section{padding:18px;border-radius:18px;background:linear-gradient(115deg,#103731,#00614e);color:white;margin-bottom:16px;text-align:left}strong{font-size:21px;letter-spacing:-.5px}p{color:#dbfff3;margin:5px 0 13px}a{display:inline-flex;background:#0b5848;color:white;font-weight:650;padding:12px 15px;border-radius:13px;text-decoration:none;overflow-wrap:anywhere}section a{background:#caf7d8;color:#093e31}</style><a>Mi programa de lealtad →</a>';
   const a=root.querySelector('a');a.href='/cliente?negocio='+encodeURIComponent(shop);
   if(this.hasAttribute('compact')&&!this.proof){
    const size=this.getAttribute('floating');
    a.textContent=size==='icon'?'♡':size==='full'?'Mi programa de lealtad':'Lealtad';
    a.setAttribute('aria-label','Mi programa de lealtad');
    a.title='Mi programa de lealtad';
    a.style.cssText='display:flex;align-items:center;justify-content:center;min-height:42px;padding:0 10px;background:var(--tint);color:var(--accent);font-size:14px;border-radius:13px';
    if(size)this.dataset.ready='1';
    if(size)a.style.cssText+=';height:100%;box-sizing:border-box;min-height:0;padding:2px;text-align:center;font-size:'+(size==='icon'?'23px':'13px');
   }
   if(!this.proof)return;
   const section=document.createElement('section');
   section.innerHTML='<strong>Tu programa de lealtad</strong><p role="status">Comprobando tu compra…</p>';
   root.append(section);section.append(a);a.hidden=true;a.style.display='none';
   const title=section.querySelector('strong'),line=section.querySelector('p');
   const run=async()=>{
    a.style.display='none';a.onclick=null;
    try{
     const d=await apply(shop,this.proof);
     if(d.state==='invite'){
      title.textContent='¡Felicidades!';line.textContent='Con esta compra puedes sumar '+d.gains+'.';
      a.textContent='Unirme a '+info.program.title;
      const ref=encodeURIComponent(this.proof.kind+'-'+this.proof.receipt);
      a.href='/cliente?negocio='+encodeURIComponent(shop)+'&ref='+ref;
      a.onclick=e=>{try{sessionStorage.setItem('kt-invite:'+shop+':'+decodeURIComponent(ref),JSON.stringify(this.proof))}catch{e.preventDefault();line.textContent='Activa el almacenamiento del navegador para continuar.'}}
     }else{
      title.textContent=d.state==='credited'?'¡Felicidades!':'Compra registrada';
      line.textContent=d.state==='credited'?'Sumaste '+d.gains+' en '+info.program.title+'.':d.message;
      a.textContent='Ver mi perfil de cliente →';a.href='/cliente'
     }
    }catch(err){
     title.textContent=info.program.title;line.textContent=err.message;
     a.textContent='Volver a comprobar';a.onclick=e=>{e.preventDefault();run()}
    }finally{a.hidden=false;a.style.display='inline-flex'}
   };
   await run()
   if(this.proof.kind!=='order'&&a.textContent==='Volver a comprobar'){
    let tries=0;
    const retry=setInterval(async()=>{
     if(!this.isConnected||a.textContent!=='Volver a comprobar'||++tries>20){clearInterval(retry);return}
     if(!document.hidden&&line.textContent.includes('finalizada y pagada'))await run()
     else if(!document.hidden)clearInterval(retry)
    },30000)
   }
  })
 }
}
customElements.define('kt-loyalty',ClubLink);
window.showKTRating=(host,slug,kind,receipt)=>{
 if(!host||!receipt?.id||!receipt.token)return;
 const key='kt-rated-'+kind+'-'+receipt.id;
 if(host.dataset.bound===key)return;
 host.dataset.bound=key;
 const root=host.shadowRoot||host.attachShadow({mode:'open'});
 root.innerHTML='<style>:host{display:block;color:#20372e;text-align:left;font:15px/1.45 system-ui;margin:18px auto;max-width:460px;background:#f6faf7;border:1px solid #dae8dd;border-radius:20px;padding:16px;box-sizing:border-box}h3,p{margin:0 0 8px}p{font-size:13px;color:#516b60}fieldset{border:0;padding:0;margin:12px 0}legend{font-weight:600}button{cursor:pointer;font:inherit;background:#115743;color:white;border:0;border-radius:14px;padding:12px 18px;font-weight:650}label{position:relative;display:inline-grid;place-items:center;color:#c0cec5;width:20%;height:44px;font-size:31px;cursor:pointer}input{position:absolute;opacity:0;width:100%;height:100%;margin:0;cursor:pointer}label:focus-within{outline:2px solid #11634e;border-radius:10px}.lit{color:#d58a09}button:disabled{opacity:.6}</style><form><h3>¿Cómo te fue?</h3><p>Elige de 1 a 5 estrellas. Solo se publican los promedios y el número de valoraciones.</p></form><p role="status"></p>';
 const club=document.createElement('kt-loyalty');club.proof={kind,receipt:receipt.id,token:receipt.token};root.prepend(club);
 const form=root.querySelector('form'),msg=root.querySelector('[role=status]');
 const thanks=()=>{form.hidden=true;msg.textContent='¡Gracias por valorar tu visita!';try{localStorage.setItem(key,'1')}catch{}};
 try{if(localStorage.getItem(key)){thanks();return}}catch{}
 for(const [field,name] of [['attention','Atención'],['quality',kind==='order'?'Sabor':'Calidad del servicio'],['speed','Rapidez']]){
  const row=document.createElement('fieldset');row.innerHTML='<legend>'+name+'</legend>';
  for(let n=1;n<=5;n++){
   const label=document.createElement('label');label.textContent='★';
   const radio=document.createElement('input');radio.type='radio';radio.required=true;radio.name=field;radio.value=n;radio.setAttribute('aria-label',n+' de 5');
   radio.onchange=()=>row.querySelectorAll('label').forEach((x,i)=>x.classList.toggle('lit',i<n));
   label.append(radio);row.append(label)
  }
  form.append(row)
 }
 const submit=document.createElement('button');submit.type='submit';submit.textContent='Enviar valoración';form.append(submit);
 form.onsubmit=async e=>{
  e.preventDefault();submit.disabled=true;msg.textContent='';
  const data={kind,receipt:receipt.id,token:receipt.token};for(const [k,v] of new FormData(form))data[k]=Number(v);
  try{
   const res=await fetch('/api/flowpass/public/'+encodeURIComponent(slug)+'/rating',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
   if(res.ok||res.status===409){thanks();return}
   const err=await res.json();msg.textContent=typeof err.detail==='string'?err.detail:'Revisa tus estrellas e inténtalo de nuevo.'
  }catch{msg.textContent='No se pudo enviar. Vuelve a intentarlo.'}finally{submit.disabled=false}
 }
};
})();