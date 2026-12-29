/* V27 photo/PDF import UI regression. Fake DOM, no real businesses or API costs. */
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=path.join(__dirname,'../web');
const js=fs.readFileSync(path.join(root,'premium_online.js'),'utf8');
const css=fs.readFileSync(path.join(root,'menu_import_v26.css'),'utf8');
const html=fs.readFileSync(path.join(root,'premium_online.html'),'utf8');
new Function(js);
assert(html.includes('/menu_import_v26.css?v='));
assert(html.includes('/premium_online.js?v='));
assert(html.includes('data-ui-revision="'));
assert(js.includes('name="consent" required'));
assert(js.includes('id="menu-visual-form"'));
assert(js.includes('data-op="menu-visual-add"'));
assert(js.includes("if(op==='menu-visual-add'){addVisualMenuRow();return}"));
assert(js.includes("else if(form.id==='menu-visual-form')await analyzeVisualMenu(form)"));
assert(js.includes('state.modal===\'menu-import\''));
assert(css.includes('#overlay .kt-menu-ai-product'));
assert(css.includes('#overlay #menu-visual-form'));
let brace=0,min=0;
for(const char of css){brace+=char==='{'?1:char==='}'?-1:0;min=Math.min(min,brace)}
assert.equal(brace,0);assert.equal(min,0);
const start=js.indexOf('async function checkMenuVisionCapabilities()');
const end=js.indexOf('function productEditor(p=null){',start);
assert(start>=0&&end>start);
const src=js.slice(start,end);
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const state={modal:'menu-import',bid:'test-business'};
const holder={innerHTML:'',textContent:'',isConnected:true};
const status={textContent:'',isConnected:true};
const document={
 getElementById:id=>id==='menu-import-preview'?holder:id==='menu-visual-status'?status:null,
 querySelectorAll:()=>[],createElement:()=>({}),body:{},
};
const fn=new Function('state','document','esc','mxn','pesos','api','can','fetch','FormData','AbortController','URL','Blob','Image','File','setTimeout','clearTimeout','notice','closeModal','refresh',
 'function uiIcon(name){return name} let menuImportPreview=null;'+src+
 ';return {showVisualMenuPreview,visualMenuRowMarkup,collectVisualMenuRows,prepareVisualMenuFile,checkMenuVisionCapabilities,getPreview:()=>menuImportPreview}')(
 state,document,esc,number=>'$'+(number/100).toFixed(2),
 value=>Math.round(Number(String(value).replace(',','.'))*100),
 async()=>({visual_enabled:false}),
 ()=>true,async()=>({}),class {},class {},{},class {},class {},class {},
 ()=>0,()=>{},()=>{},()=>{},async()=>{}
);
(async()=>{
 await fn.checkMenuVisionCapabilities();
 assert(status.textContent.includes('OPENAI_API_KEY'));
 fn.showVisualMenuPreview({
  rows:[
   {line:1,name:'Café',category:'Bebidas',description:'Original',price_cents:4500,
     available:true,status:'ready',message:'',include:true},
   {line:2,name:'Sopa',category:'Comidas',description:'',price_cents:null,
     available:true,status:'review',message:'Precio ilegible',include:false},
   {line:3,name:'Torta',category:'Comidas',description:'',price_cents:8500,
     available:false,status:'duplicate',message:'Duplicado',include:false}
  ],
  total:3,ready_count:1,review_count:1,duplicate_count:1,warnings:['Imagen de baja calidad']
 });
 assert(holder.innerHTML.includes('3 detectados'));
 assert(holder.innerHTML.includes('Precio ilegible'));
 assert(holder.innerHTML.includes('Imagen de baja calidad'));
 assert.equal((holder.innerHTML.match(/class="kt-menu-ai-product"/g)||[]).length,3);
 assert.equal((holder.innerHTML.match(/data-ai-field="include" checked/g)||[]).length,1);
 assert(holder.innerHTML.includes('value="45.00"'));
 assert.equal(fn.getPreview().visual,true);
 const malicious=fn.visualMenuRowMarkup({
  line:2,name:'<img src=x onerror=alert(1)>',category:'Bebidas',price_cents:5000,
  description:'<script>evil</script>',status:'review',message:'<b>oops</b>',include:false
 },1);
 assert(!malicious.includes('<script>')&&!malicious.includes('<img src=x')&&!malicious.includes('<b>oops</b>'));
 const rows=[
  {include:true,name:'Café',category:'Bebidas',description:'Tostado',price:'45.50',available:true},
  {include:false,name:'Café erroneo',category:'Bebidas',description:'',price:'',available:true}
 ];
 const fakeDoc={
  querySelectorAll:selector=>selector==='#kt-menu-visual-rows .kt-menu-ai-product'?
   rows.map(row=>({
    querySelector:selector=>{const key=/data-ai-field="([^"]+)"/.exec(selector)?.[1];return {
     value:row[key],checked:key==='include'||key==='available'?!!row[key]:undefined
    }}
   })):[]
 };
 const collect=new Function('document','pesos','state',
  "function collectVisualMenuRows(){"+js.slice(
    js.indexOf(' const cards=[...document.querySelectorAll(',js.indexOf('function collectVisualMenuRows(){')),
    js.indexOf('\n}\nasync function analyzeVisualMenu(',js.indexOf('function collectVisualMenuRows(){'))
  )+'\n};return collectVisualMenuRows')(
  fakeDoc, value=>Math.round(Number(String(value).replace(',','.'))*100),state);
 const selected=collect();
 assert.equal(selected.length,1);
 assert.equal(selected[0].price_cents,4550);
 assert.equal(selected[0].name,'Café');
 rows[0].price='45.123';
 assert.throws(()=>collect(),/precio/i,'Invalid fractional cents must not be submitted');
 console.log('MENU_VISUAL_V27_EDITABLE_PREVIEW_OK');
})().catch(error=>{console.error(error);process.exitCode=1});
