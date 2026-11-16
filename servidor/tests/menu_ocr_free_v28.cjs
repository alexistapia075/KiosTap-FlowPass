/* V28 free OCR: parse, device-only recognition, PDF text/scans and UI safeguards. */
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const dir=path.join(__dirname,'../web');
const core=fs.readFileSync(path.join(dir,'menu_ocr_free_v28.js'),'utf8');
const ui=fs.readFileSync(path.join(dir,'premium_online.js'),'utf8');
const html=fs.readFileSync(path.join(dir,'premium_online.html'),'utf8');
const css=fs.readFileSync(path.join(dir,'menu_import_v26.css'),'utf8');
new Function('window',core);new Function(ui);
assert(html.includes('/menu_ocr_free_v28.js?v=31-1'));
assert(html.includes('/premium_online.js?v=20261116-simple-v32-contrast1'));
assert(html.includes('data-ui-revision="31"'));
assert(ui.includes('id="menu-free-ocr-form"'));
assert(ui.includes('Reconocer gratis'));
assert(ui.includes('IA avanzada (opcional, con costo por uso)'));
assert(ui.includes("form.id==='menu-free-ocr-form'"));
assert(ui.includes("const products=data.visual?collectVisualMenuRows():data.products"));
assert(ui.includes("(!data.visual&&!data.products?.length)"),'Photo preview must be committable');
assert(ui.includes('menuOCRAbortController.abort()'));
assert(css.includes('.kt-menu-free-ocr'));
assert(css.includes('.kt-menu-paid-advanced'));
let depth=0,min=0;for(const x of css){depth+=x==='{'?1:x==='}'?-1:0;min=Math.min(min,depth)}
assert.equal(depth,0);assert.equal(min,0);
let networkCalls=0,createdWorker=0,terminated=0,renderedPages=0,language='',pictureUrlCalls=0;
const textOutput='BEBIDAS\nCafé americano $50.00\nJugo de naranja 35\nCOMIDAS:\nTorta especial 85.50';
const root={
 setTimeout,clearTimeout,
 URL:{createObjectURL(){pictureUrlCalls++;return 'blob:local-only'},revokeObjectURL(){}},
 document:{head:{appendChild(script){networkCalls++;assert(script.src.includes('tesseract.js@6.0.1'));root.Tesseract=fakeTesseract;Promise.resolve().then(()=>script.onload())}},
  createElement(tag){
   if(tag==='script')return {remove(){},crossOrigin:'',onload:null,onerror:null};
   if(tag==='canvas')return {width:0,height:0,
    getContext(){return {fillRect(){},drawImage(){},set fillStyle(v){}}}};
   throw Error('Unknown tag '+tag);
  }},
 Image:class {naturalWidth=850;naturalHeight=650;set src(v){Promise.resolve().then(()=>this.onload())}},
};
const fakeTesseract={async createWorker(lang,engine,options){
 createdWorker++;language=lang;assert.equal(lang,'spa');assert.equal(engine,1);
 assert(options.logger);
 return {async recognize(canvas){assert(canvas.width>0);return {data:{text:textOutput,confidence:92}}},
  terminate(){terminated++}};
}};
new Function('window',core)(root);
const ocr=root.KiosTapMenuOCR;
assert.equal(ocr.sourceVersion,'31');
const sample=ocr.parseText(textOutput,[],{confidence:93});
assert.deepEqual(sample.rows.map(x=>x.price_cents),[5000,3500,8550]);
assert.deepEqual(sample.rows.map(x=>x.category),['Bebidas','Bebidas','Comidas']);
assert.equal(sample.ready_count,3);
const duplicates=ocr.parseText('TACOS\nTaco pastor $25\nTaco pastor $25\nTaco arrachera 30,50',
 [{name:'Taco pastor',category:'Tacos'}],{confidence:91});
assert.equal(duplicates.duplicate_count,2);
assert.equal(duplicates.ready_count,1);
assert.equal(duplicates.rows[0].include,false);
const doubtful=ocr.parseText('PIZZAS\nPizza Pepperoni 170.00',[],{confidence:30});
assert.equal(doubtful.rows[0].status,'review');assert.equal(doubtful.rows[0].include,false);
const missing=ocr.parseText('Hamburguesas\nHamburguesa especial',[],{confidence:20});
assert(missing.rows.length>0);
assert.equal(missing.rows[0].price_cents,null);
assert.equal(missing.rows[0].include,false);
assert.throws(()=>ocr.parseText('',[],{}),/No pude leer productos/);
const imageFile={name:'carta.jpg',type:'image/jpeg',size:40000};
(async()=>{
 const progress=[];
 const preview=await ocr.scanFile(imageFile,{onProgress:v=>progress.push(v)});
 assert.equal(preview.ready_count,3);
 assert.equal(preview.external_ai_used,false);
 assert.equal(preview.saved,false);
 assert.equal(createdWorker,1);
 assert.equal(terminated,1);
 assert.equal(networkCalls,1,'Only the OCR library is loaded, never the photo');
 assert.equal(language,'spa');
 assert.equal(pictureUrlCalls,1);
 assert(progress.some(x=>x.includes('Descargando OCR')));
 assert(progress.some(x=>x.includes('Preparando imagen')));
 // Digital PDFs should not even invoke OCR when text is selectable.
 const digital={
  numPages:1,
  async getPage(){return {async getTextContent(){return {items:[
   {str:'BEBIDAS',transform:[1,0,0,1,45,500]},
   {str:'Café americano',transform:[1,0,0,1,45,470]},
   {str:'50.00',transform:[1,0,0,1,400,470]},
  ]}},cleanup(){}}},async destroy(){}
 };
 root.pdfjsLib={GlobalWorkerOptions:{},getDocument({data}){assert(data instanceof Uint8Array);return {promise:Promise.resolve(digital)}}};
 const pdfFile={name:'menu.pdf',type:'application/pdf',size:3000,async arrayBuffer(){return new Uint8Array([37,80,68,70]).buffer}};
 const pdf=await ocr.scanFile(pdfFile);
 assert.equal(pdf.ready_count,1);
 assert.equal(pdf.rows[0].price_cents,5000);
 assert.equal(createdWorker,1,'PDF selectable text should not load OCR engine');
 assert.equal(pdf.external_ai_used,false);
 // Scanned PDF pages are rasterized locally and recognized.
 const scanned={numPages:1,
  async getPage(){return {
   async getTextContent(){return {items:[]}},
   getViewport({scale}){return {width:612*scale,height:792*scale}},
   render(){renderedPages++;return {promise:Promise.resolve()}},cleanup(){}
  }},async destroy(){}
 };
 root.pdfjsLib.getDocument=()=>({promise:Promise.resolve(scanned)});
 const pdfScan=await ocr.scanFile(pdfFile);
 assert.equal(pdfScan.ready_count,3);
 assert.equal(renderedPages,1);
 assert.equal(createdWorker,2);
 assert.equal(terminated,2);
 assert.equal(networkCalls,1,'No third-party document upload');
 await assert.rejects(ocr.scanFile({name:'huge.png',type:'image/png',size:8*1024*1024}),/6 MB/);
 const cancel=new AbortController();cancel.abort();
 await assert.rejects(ocr.scanFile(imageFile,{signal:cancel.signal}),/cancelado/i);
 console.log('FREE_MENU_OCR_V28_DEVICE_ONLY_OK');
})().catch(e=>{console.error(e);process.exitCode=1});
