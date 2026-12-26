(()=>{'use strict';
let current;
class ClubLink extends HTMLElement {
 connectedCallback(){
  const shop=decodeURIComponent(location.pathname.split('/').filter(Boolean).pop()||'');
  current??=fetch('/api/loyalty/'+encodeURIComponent(shop),{cache:'no-store'}).then(r=>r.ok?r.json():null).catch(()=>null);
  current.then(info=>{
   if(!info?.program||!this.isConnected||this.shadowRoot)return;
   const root=this.attachShadow({mode:'open'});
   root.innerHTML='<style>:host{display:block;margin:12px auto}a{display:inline-flex;background:#0b5848;color:white;font:650 14px system-ui;padding:13px 17px;border-radius:14px;text-decoration:none}</style><a>Mi tarjeta de lealtad →</a>';
   const a=root.querySelector('a');a.href='/tarjeta?negocio='+encodeURIComponent(shop);
   if(this.proof){
    a.textContent='Sumar compra a mi tarjeta →';
    const ref=encodeURIComponent(this.proof.kind+'-'+this.proof.receipt);
    a.href+='&ref='+encodeURIComponent(ref);
    a.onclick=e=>{try{sessionStorage.setItem('kt-club:'+shop+':receipt:'+ref,JSON.stringify(this.proof))}catch{e.preventDefault();a.textContent='Activa el almacenamiento del navegador para continuar.'}}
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