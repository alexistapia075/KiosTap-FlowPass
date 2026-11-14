/* KiosTap V28 — free, on-device OCR. No image or PDF is uploaded.
   Third-party open-source recognition files are fetched lazily on first use.
   Source is pinned so routine deployments do not silently upgrade engines. */
(function(root){
'use strict';
const TESSERACT_SRC='https://cdn.jsdelivr.net/npm/tesseract.js@6.0.1/dist/tesseract.min.js';
const PDF_SRC='https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.min.js';
const PDF_WORKER='https://cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js';
const MAX_BYTES=6*1024*1024,MAX_PAGES=6,MAX_PRODUCTS=200;
const STATUS='El reconocimiento es aproximado. Revisa nombres, cantidades y precios antes de guardar.';
const scriptTasks={};

function loadScript(url,globalName){
 if(root[globalName])return Promise.resolve(root[globalName]);
 if(scriptTasks[url])return scriptTasks[url];
 scriptTasks[url]=new Promise((resolve,reject)=>{
  if(!root.document?.createElement) return reject(Error('El navegador no permite cargar el reconocimiento'));
  const script=root.document.createElement('script');script.src=url;script.async=true;script.crossOrigin='anonymous';
  let settled=false;
  const timer=root.setTimeout(()=>{
   if(settled)return;settled=true;script.remove();
   reject(Error('No se pudo cargar el motor gratuito. Revisa tu conexión a internet y vuelve a intentarlo.'));
  },30000);
  script.onload=()=>{
   if(settled)return;settled=true;root.clearTimeout(timer);
   if(root[globalName])resolve(root[globalName]);
   else reject(Error('El motor descargado no pudo iniciar. Prueba con otro navegador.'));
  };
  script.onerror=()=>{
   if(settled)return;settled=true;root.clearTimeout(timer);
   reject(Error('No se pudo descargar el OCR gratuito. Verifica internet o bloqueadores de contenido.'));
  };
  (root.document.head||root.document.body).appendChild(script);
 }).catch(err=>{delete scriptTasks[url];throw err});
 return scriptTasks[url];
}
const norm=s=>String(s||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLocaleLowerCase('es').trim().replace(/\s+/g,' ');
const sectionLine=s=>s.replace(/^[•*\-]\s*/,'').replace(/:$/,'').trim();
const categoryCandidate=line=>{
 const s=sectionLine(line);
 return s.length>=3&&s.length<=44&&!/\d/.test(s)&&
   (line.endsWith(':') || (s===s.toUpperCase() && /[A-ZÁÉÍÓÚÑ]/.test(s)))&&
   !/^(MENU|MENÚ|PRECIOS|CARTA|DESCRIPCIÓN|DESCRIPCION|MXN|DISPONIBLE)$/i.test(s);
};
function cleanedLine(line){
 return String(line||'').normalize('NFKC').replace(/[ \t]+/g,' ').replace(/^[\s•*·]+/,'').trim();
}
function numericPrice(value){
 const s=String(value||'').replace(/\s/g,'').replace(/^[\$]/,'');
 if(!/^\d{1,6}(?:[.,]\d{1,2})?$/.test(s))return null;
 const cents=Math.round(Number(s.replace(',','.'))*100);
 return Number.isSafeInteger(cents)&&cents>=0&&cents<=10000000?cents:null;
}
function extractPrice(line){
 const s=cleanedLine(line).replace(/[.·•_—–]{3,}/g,'  ');
 // Name .... $85.00  or  Name 85,50
 let m=s.match(/^(.{3,130}?)\s+(?:MXN\s*)?[$]?\s*(\d{1,6}(?:[.,]\d{1,2})?)\s*(?:MXN|pesos)?$/i);
 if(m){
  const name=m[1].replace(/[\s.\-—–|:]+$/g,'').trim();
  const price=numericPrice(m[2]);
  if(price!==null&&name&&/[A-Za-zÁÉÍÓÚÑáéíóúñ]/.test(name))return {name,price};
 }
 // Some menus put "$85: Torta" at the beginning.
 m=s.match(/^\$?\s*(\d{1,6}(?:[.,]\d{1,2})?)\s*[-:|]\s*(.{3,130})$/);
 if(m){
  const price=numericPrice(m[1]);
  if(price!==null&&/[A-Za-zÁÉÍÓÚÑáéíóúñ]/.test(m[2]))return {name:m[2].trim(),price};
 }
 return null;
}
function parseText(text,existing=[],options={}){
 const lines=String(text||'').slice(0,65000).split(/\r?\n/).map(cleanedLine).filter(Boolean);
 const existingKeys=new Set((existing||[]).map(x=>norm(x.name)+'|'+norm(x.category||'General')));
 const seen=new Set(),rows=[],warnings=[STATUS];
 let category='General',noPriceCount=0,matched=0;
 const overallConfidence=Number(options.confidence);
 for(let i=0;i<lines.length&&rows.length<MAX_PRODUCTS;i++){
  const line=lines[i];
  if(categoryCandidate(line)){category=sectionLine(line).slice(0,60).toLowerCase().replace(/\b[\p{L}]/gu,m=>m.toUpperCase());continue}
  let result=extractPrice(line);
  if(!result && /^[\$]?\s*\d{1,6}(?:[.,]\d{1,2})?\s*(?:MXN)?$/i.test(line)&&i>0){
   const candidate=lines[i-1];
   if(candidate&&!categoryCandidate(candidate)&&!extractPrice(candidate)&&
      /[A-Za-zÁÉÍÓÚÑáéíóúñ]/.test(candidate)&&candidate.length<=100){
     const price=numericPrice(line.replace(/\s*MXN$/i,''));
     if(price!==null)result={name:candidate,price};
   }
  }
  if(!result)continue;
  const name=result.name.replace(/^(?:\d+\s*[.)-]\s*|[$]\s*)/,'').trim().slice(0,100);
  if(!name||name.length<3)continue;
  const key=norm(name)+'|'+norm(category);
  const duplicate=seen.has(key)||existingKeys.has(key);
  // OCR can read "8" as "3" even with high overall confidence.
  // A verified label-price pairing is still MEDIUM confidence only.
  const confidence=overallConfidence>=60?'medium':'low';
  const include=!!(result.price!==null&&!duplicate&&confidence==='medium');
  const status=duplicate?'duplicate':include?'ready':'review';
  rows.push({line:i+1,name,category,description:'',price_cents:result.price,
   available:true,include,status,message:duplicate?'Ya existe o está repetido en esta lectura':
    confidence==='low'?'Lectura poco clara: verifica el precio':'Precio obtenido por OCR: verifica antes de importar'});
  seen.add(key);matched++;
 }
 if(lines.length>0&&matched===0){
  // Do not hallucinate prices from unrecognizable layouts. Show a few
  // probable product names as unselected items for the owner to complete.
  for(const line of lines){
   if(rows.length>=20)break;
   if(categoryCandidate(line)||line.length<4||line.length>90||!/[a-záéíóúñ]/i.test(line)
    ||/^(tel[eé]fono|instagram|facebook|horario|direcci[oó]n|www\.|@)/i.test(line))continue;
   const key=norm(line)+'|'+norm(category);
   if(seen.has(key))continue;
   rows.push({line:rows.length+1,name:line.slice(0,100),category,description:'',
    price_cents:null,available:true,include:false,status:'review',
    message:'No se reconoció un precio: escríbelo antes de incluir'});
   seen.add(key);
  }
  warnings.push('No se identificaron precios seguros; completa o corrige las filas antes de incluirlas.');
 }
 if(!rows.length)throw Error('No pude leer productos. Prueba una foto más nítida o usa Excel/CSV.');
 if(rows.length>=MAX_PRODUCTS)warnings.push('El lote se limitó a 200 productos.');
 return {rows,total:rows.length,ready_count:rows.filter(r=>r.include).length,
  review_count:rows.filter(r=>r.status==='review').length,
  duplicate_count:rows.filter(r=>r.status==='duplicate').length,
  warnings,engine:'ocr_local',external_ai_used:false,saved:false,raw_text:String(text||'').slice(0,65000)};
}
async function imageCanvas(file){
 const url=root.URL.createObjectURL(file);
 try{
  const img=await new Promise((resolve,reject)=>{
   const image=new root.Image();
   image.onload=()=>resolve(image);
   image.onerror=()=>reject(Error('Esta foto no se puede abrir. Intenta exportarla como JPG.'));
   image.src=url;
  });
  const ratio=Math.min(1,1900/Math.max(img.naturalWidth,img.naturalHeight));
  if(!ratio||img.naturalWidth*img.naturalHeight>25000000)throw Error('La imagen es demasiado grande');
  const canvas=root.document.createElement('canvas');
  canvas.width=Math.max(1,Math.round(img.naturalWidth*ratio));
  canvas.height=Math.max(1,Math.round(img.naturalHeight*ratio));
  const context=canvas.getContext('2d');
  if(!context)throw Error('No se pudo preparar la imagen para OCR');
  context.fillStyle='#fff';context.fillRect(0,0,canvas.width,canvas.height);
  context.drawImage(img,0,0,canvas.width,canvas.height);
  return canvas;
 }finally{root.URL.revokeObjectURL(url)}
}
async function pdfCanvas(page){
 const base=page.getViewport({scale:1});
 const scale=Math.min(2,1900/Math.max(base.width,base.height));
 const viewport=page.getViewport({scale});
 const canvas=root.document.createElement('canvas');
 canvas.width=Math.max(1,Math.floor(viewport.width));
 canvas.height=Math.max(1,Math.floor(viewport.height));
 const context=canvas.getContext('2d');
 context.fillStyle='#fff';context.fillRect(0,0,canvas.width,canvas.height);
 await page.render({canvasContext:context,viewport}).promise;
 return canvas;
}
function pdfLines(items){
 const lines=[];
 for(const item of items||[]){
  const word=String(item.str||'').trim();
  if(!word)continue;
  const x=Number(item.transform?.[4]||0), y=Number(item.transform?.[5]||0);
  if(!Number.isFinite(x)||!Number.isFinite(y))continue;
  let line=lines.find(row=>Math.abs(row.y-y)<4);
  if(!line){line={y,words:[]};lines.push(line)}
  line.words.push({x,text:word});
 }
 return lines.sort((a,b)=>b.y-a.y).map(row=>row.words.sort((a,b)=>a.x-b.x).map(x=>x.text).join(' ')).join('\n');
}
function ensureActive(signal){if(signal?.aborted)throw Error('Análisis cancelado');}
async function scanFile(file,{onProgress=()=>{},signal=null,existing=[]}={}){
 if(!file||!file.size)throw Error('Selecciona una foto o un PDF');
 if(file.size>MAX_BYTES)throw Error('Máximo 6 MB por archivo');
 const pdf=/\.pdf$/i.test(file.name||'')||file.type==='application/pdf';
 const picture=/\.(jpe?g|png|webp|heic|heif)$/i.test(file.name||'')||file.type.startsWith('image/');
 if(!pdf&&!picture)throw Error('Solo se admiten JPG, PNG, WebP, HEIC y PDF');
 ensureActive(signal);
 let worker=null,documentTask=null,pdfDoc=null;
 let tesseract=null;
 const ensureWorker=async()=>{
  if(worker)return worker;
  onProgress('Descargando OCR gratuito…');
  tesseract=await loadScript(TESSERACT_SRC,'Tesseract');
  ensureActive(signal);
  worker=await tesseract.createWorker('spa',1,{
   logger:event=>{
    if(event?.status==='recognizing text'&&Number.isFinite(event.progress))
     onProgress('Leyendo texto… '+Math.round(event.progress*100)+'%');
   }
  });
  ensureActive(signal);
  return worker;
 };
 const terminate=()=>{if(worker){try{worker.terminate()}catch{}worker=null}};
 if(signal)signal.addEventListener('abort',terminate,{once:true});
 try{
  let chunks=[],confidence=0,hadRecognized=0;
  if(pdf){
   onProgress('Abriendo PDF en tu dispositivo…');
   const pdfjs=await loadScript(PDF_SRC,'pdfjsLib');ensureActive(signal);
   pdfjs.GlobalWorkerOptions.workerSrc=PDF_WORKER;
   const bytes=new Uint8Array(await file.arrayBuffer());
   documentTask=pdfjs.getDocument({data:bytes,isEvalSupported:false});
   pdfDoc=await documentTask.promise;
   if(pdfDoc.numPages<1||pdfDoc.numPages>MAX_PAGES)throw Error('El PDF debe tener de 1 a 6 páginas');
   for(let i=1;i<=pdfDoc.numPages;i++){
    ensureActive(signal);
    const page=await pdfDoc.getPage(i);
    const textContent=await page.getTextContent();
    const selectable=pdfLines(textContent?.items);
    if(selectable&&parseTextSafely(selectable,existing).ready_count>0){
     chunks.push(selectable);
     onProgress('Página '+i+'/'+pdfDoc.numPages+': texto leído sin IA');
    }else{
     onProgress('Página '+i+'/'+pdfDoc.numPages+': reconociendo escaneo…');
     const canvas=await pdfCanvas(page);
     try{
      const engine=await ensureWorker();
      const result=await engine.recognize(canvas);
      ensureActive(signal);
      chunks.push(String(result?.data?.text||''));
      confidence+=Number(result?.data?.confidence)||0;
      hadRecognized++;
     }finally{canvas.width=0;canvas.height=0}
    }
    page.cleanup();
   }
  }else{
   onProgress('Preparando imagen…');
   const canvas=await imageCanvas(file);ensureActive(signal);
   try{
    const engine=await ensureWorker();
    const result=await engine.recognize(canvas);
    ensureActive(signal);
    chunks.push(String(result?.data?.text||''));
    confidence=Number(result?.data?.confidence)||0;
    hadRecognized=1;
   }finally{canvas.width=0;canvas.height=0}
  }
  ensureActive(signal);
  const rawText=chunks.join('\n');
  const preview=parseText(rawText,existing,{confidence:hadRecognized?
   confidence/hadRecognized:90});
  preview.warnings.unshift(pdf?
   'PDF procesado en este dispositivo: revisa los precios de cada página.':
   'Foto procesada en este dispositivo: revisa cada precio reconocido.');
  return preview;
 }catch(error){
  if(signal?.aborted)throw Error('Análisis cancelado');
  throw error;
 }finally{
  terminate();
  if(pdfDoc)try{await pdfDoc.destroy()}catch{}
  else if(documentTask)try{await documentTask.destroy()}catch{}
  if(signal)signal.removeEventListener('abort',terminate);
 }
}
function parseTextSafely(text,existing){
 try{return parseText(text,existing,{confidence:90})}
 catch{return {ready_count:0}}
}
root.KiosTapMenuOCR=Object.freeze({scanFile,parseText,parseTextSafely,
  sourceVersion:'28',thirdParty:{tesseract:TESSERACT_SRC,pdfjs:PDF_SRC}});
})(typeof window!=='undefined'?window:globalThis);
