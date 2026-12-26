/* Loyalty cards shared by the owner preview and both wallets. */
(()=>{
'use strict';
const finishes={pine:'Esmeralda',ink:'Grafito',ocean:'Zafiro',berry:'Borgoña',clay:'Cobre'};
function engraving(){
 let lines='';
 for(let i=0;i<44;i++){
  lines+='<path d="M '+(30+i*7)+' 330 C '+(340+i*4)+' '+(200-i*4)+' '+(300+i*4)+' '+(380-i*6)+' 575 '+(20+i*4)+'"/>';
 }
 return '<svg viewBox="0 0 500 305" preserveAspectRatio="none" class="lc-lines" aria-hidden="true" fill="none" stroke="currentColor" stroke-width=".75">'+lines+'</svg>'
}
const pattern=engraving();
function draw(host,b,example=false){
 const p=b.program,skin=Object.hasOwn(finishes,p.finish)?p.finish:'pine';
 const card=document.createElement('div');card.className='lc-card';card.dataset.finish=skin;
 if((p.title||'').length>24||b.name.length>42||b.level?.name?.length>10||b.points>99999)card.classList.add('lc-long');
 card.innerHTML=pattern+'<div class="lc-top"><div class="lc-name"></div><div class="lc-seal" aria-hidden="true">✦</div></div><div class="lc-title"></div><div class="lc-bottom"><div class="lc-values"></div><div class="lc-sign">KiosTap</div></div>';
 card.querySelector('.lc-name').textContent=b.name;
 card.querySelector('.lc-title').textContent=p.title||'Mi programa';
 const values=card.querySelector('.lc-values');
 function value(n,label){
  const col=document.createElement('div');const v=document.createElement('strong'),l=document.createElement('span');
  v.textContent=n;l.textContent=label;col.append(v,l);values.append(col)
 }
 if(p.stamps)value((b.stamps||0)+' / '+p.visits,'Sellos');
 if(p.points)value(Number(b.points||0).toLocaleString('es-MX'),'Puntos');
 if(p.levels)value(b.level?.name||'Inicial','Nivel');
 if(!values.childElementCount)value('Club','Membresía');
 if(!p.active&&!example)card.classList.add('lc-paused');
 host.replaceChildren(card);
}
function sample(host,p,name){
 draw(host,{program:p,name,stamps:Math.floor(p.visits*.65),points:Math.round(p.goal*.72),level:p.tiers?.[0]},true);
}
function swatches(host,selected,fn){
 for(const [id,name] of Object.entries(finishes)){
  const btn=document.createElement('button');btn.type='button';btn.dataset.finish=id;btn.title=name;btn.setAttribute('aria-label',name);btn.setAttribute('aria-pressed',String(selected===id));
  btn.onclick=()=>{for(const x of host.children)x.setAttribute('aria-pressed',String(x===btn));fn(id,name)};
  host.append(btn)
 }
}
window.KTCard={draw,sample,swatches,finishes};
})();