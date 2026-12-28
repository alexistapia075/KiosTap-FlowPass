/* V28 UI workflow: free OCR never invokes paid endpoint or uploads photo. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const src=fs.readFileSync(path.join(__dirname,'../web/premium_online.js'),'utf8');
new Function(src);
const part=(a,b)=>{
 const i=src.indexOf(a),j=src.indexOf(b,i+a.length);
 assert(i>=0&&j>i,'Missing '+a);
 return src.slice(i,j);
};
assert(src.includes('id="menu-free-ocr-form"'));
assert(src.includes('<details class="kt-menu-paid-advanced">'));
assert(src.includes("form.id==='menu-free-ocr-form'"));
assert(src.includes("else if(form.id==='menu-visual-form')await analyzeVisualMenu(form)"));
assert(src.includes("const products=data.visual?collectVisualMenuRows():data.products"));
assert(src.includes("(!data.visual&&!data.products?.length)"));
const getSrc=part('async function analyzeFreeMenu(form){','async function analyzeVisualMenu(form){');
const commitSrc=part('async function commitMenuImport(){','function downloadMenuImportTemplate(){');
let scanned=false,calls=[],progress=[],showCount=0,uploaded=false;
const state={bid:'test-business',modal:'menu-import',products:[{name:'Sopa',category:'Comidas'}]};
const upload={name:'Carta.JPG',type:'image/jpeg',size:24000};
const button={disabled:false,textContent:'📷 Reconocer gratis',isConnected:true};
const holder={textContent:'',isConnected:true};
const status={textContent:'',isConnected:true};
const form={
 querySelector:q=>q==='button[type="submit"]'?button:null,
 elements:{namedItem:key=>key==='file'?{files:[upload]}:null}
};
const document={getElementById:id=>id==='menu-free-status'?status:id==='menu-import-preview'?holder:null};
const preview={
 rows:[{name:'Café',category:'Bebidas',description:'',price_cents:4500,status:'ready',include:true}],
 total:1,ready_count:1,review_count:0,duplicate_count:0,warnings:[],
 engine:'ocr_local',external_ai_used:false,saved:false
};
const engine={async scanFile(file,{signal,existing,onProgress}){
 scanned=true;
 assert.equal(file,upload);
 assert.deepEqual(existing,state.products);
 assert.equal(signal.aborted,false);
 onProgress('Leyendo texto…');
 return preview;
}};
const scan=new Function('state','window','document','can','prepareVisualMenuFile','showVisualMenuPreview','AbortController',
 'function uiIcon(name){return name} let menuImportPreview=null,menuOCRAbortController=null;'+getSrc+
 ';return {run:analyzeFreeMenu,active:()=>menuOCRAbortController}')(
 state,{KiosTapMenuOCR:engine},document,()=>true,async f=>f,
 data=>{showCount++;assert.equal(data,preview)},AbortController
);
(async()=>{
 await scan.run(form);
 assert.equal(scanned,true);
 assert.equal(showCount,1);
 assert.equal(button.disabled,false);
 assert(status.textContent.includes('gratuito completado'));
 assert.equal(scan.active(),null);
 // Existing V27 issue: visual preview had no .products and was rejected.
 const commit=new Function('state','can','api','closeModal','refresh','notice','collectVisualMenuRows',
 'let menuImportPreview={bid:"test-business",visual:true};'+commitSrc+
 ';return commitMenuImport')(
 state,()=>true,async(p,m,d)=>{
  calls.push({p,m,d});
  return {created:1,skipped_duplicate:0};
 },()=>{state.modal=null},async()=>{},()=>{},
 ()=>[{name:'Café',category:'Bebidas',description:'',price_cents:4500,available:true}]
 );
 await commit();
 assert.equal(calls.length,1);
 assert.equal(calls[0].p,'/businesses/test-business/products/import');
 assert.equal(calls[0].m,'POST');
 assert.equal(calls[0].d.products[0].price_cents,4500);
 assert.equal(uploaded,false);
 console.log('FREE_MENU_OCR_V28_UI_NO_UPLOAD_OK');
})().catch(e=>{console.error(e);process.exitCode=1});
