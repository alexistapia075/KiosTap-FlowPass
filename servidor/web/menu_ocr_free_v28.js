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
function cleanedLine(value){
 return String(value||'').normalize('NFKC').replace(/[\u00a0\t]+/g,' ').replace(/\s+/g,' ').trim();
}
function trimDecorations(value){
 return cleanedLine(value)
  .replace(/^[\s\-–—_=|*•·~:»«]+/g,'')
  .replace(/[\s\-–—_=|*•·~:»«]+$/g,'')
  .trim();
}
const SECTION_NAMES=Object.freeze({
 bebidas:'Bebidas',comidas:'Comidas',postres:'Postres',entradas:'Entradas',
 desayunos:'Desayunos',cocteleria:'Coctelería',cocteles:'Cócteles',
 tragos:'Tragos',vinos:'Vinos',cervezas:'Cervezas',cafes:'Cafés',
 'bebidas calientes':'Bebidas calientes','bebidas frias':'Bebidas frías',
 'platos fuertes':'Platos fuertes',platillos:'Platillos',
 hamburguesas:'Hamburguesas',pizzas:'Pizzas',tacos:'Tacos',
 ensaladas:'Ensaladas',sopas:'Sopas',snacks:'Snacks',
 'sin alcohol':'Sin alcohol',especialidades:'Especialidades',
 promos:'Promociones',promociones:'Promociones',
 'jugos':'Jugos','aguas frescas':'Aguas frescas','refrescos':'Refrescos',
 'bebidas sin alcohol':'Bebidas sin alcohol','licuados':'Licuados',
 'malteadas':'Malteadas','sándwiches':'Sándwiches','sandwiches':'Sándwiches',
 'tortas':'Tortas','mariscos':'Mariscos','sushi':'Sushi',
 'pastas':'Pastas','platos principales':'Platos principales',
 'acompanamientos':'Acompañamientos','guarniciones':'Guarniciones',
 'menú infantil':'Menú infantil','menu infantil':'Menú infantil'

});
function nonProductLine(value){
 const text=norm(trimDecorations(value));
 if(!text)return true;
 // Letter-spaced brand names and misread marks like "A KIOSTAR" must not
 // become categories or products. These often appear above the real headings.
 const compact=text.replace(/[^a-z0-9]/g,'');
 const withoutLeadingArtifact=text.replace(/^[a-z]\s+/,'').replace(/[^a-z0-9]/g,'');
 if(/^(?:kios?tap|kiostar|kiostap|flowpass|kiostapflowpass|fata(?:technologies)?)$/.test(compact)||
    /^(?:kios?tap|kiostar|kiostap|flowpass|kiostapflowpass)$/.test(withoutLeadingArtifact))return true;
 if(/\b(?:kios?tap|kiostar|flowpass)\b/.test(text))return true;
 // Headers/footers of a photographed menu, often distorted by OCR.
 if(/(?:menu\s+(?:ficticio|de\s+prueba)|precios?\s*(?:en\s*)?m[xn]n|men[uú]\s+de\s+prueba|kios\s*tap|precios\s+enmxn|restaurant\s+menu|todos\s+los\s+precios|iva\s+incluido)/i.test(text))return true;
 if(/^(?:personaliza(?:\s+tu)?\s+plato|anade\b|agrega\b|queso\s+extra\b|huevo\s+adicional\b|extras?\b|adicional\b|pagina\s+\d+\s*\/)/i.test(text))return true;
 if(/^(?:menu|carta|precios|precio|mxn|gracias\s+por\s+su\s+visita|siguenos|instagram|facebook|whatsapp|www\.)\b/i.test(text)
  && !/[$]\s*\d/.test(text))return true;
 return false;
}
function categoryFromLine(line){
 if(nonProductLine(line))return null;
 const title=trimDecorations(line).replace(/:+$/,'').trim();
 // Only named food-service sections are trusted. The old fallback accepted
 // ANY all-caps logo as a category, yielding "A Kiostar" in the test photo.
 // Unknown headings remain General and can be corrected in the preview.
 const normalized=norm(title);
 const candidates=[
  normalized,
  normalized.replace(/^[a-z]\s+/,''),
  normalized.replace(/\s+/g,'')
 ];
 const compactNames=Object.entries(SECTION_NAMES);
 for(const candidate of candidates){
  if(SECTION_NAMES[candidate])return SECTION_NAMES[candidate];
  const withoutSpaces=candidate.replace(/\s+/g,'');
  const found=compactNames.find(([key])=>key.replace(/\s+/g,'')===withoutSpaces);
  if(found)return found[1];
 }
 return null;
}
function normalizeOCRProductName(value){
 let name=trimDecorations(value).replace(/^\d+\s*[.)-]\s*/,'').trim();
 // Tesseract occasionally interprets a bullet or shadow at the left of
 // a product as an isolated lowercase 's'/'x' before its capitalized name.
 // Avoid stripping actual words, e.g. "Sin alcohol" or "Sopa".
 name=name.replace(/^[sx]\s+(?=[A-ZÁÉÍÓÚÑ][a-záéíóúñ])/,'');
 return name.trim();
}
function numericPrice(value){
 const raw=String(value??'').replace(/\s/g,'').replace(/^[\$]/,'');
 if(!/^\d{1,6}(?:[.,]\d{1,2})?$/.test(raw))return null;
 const cents=Math.round(Number(raw.replace(',','.'))*100);
 return Number.isSafeInteger(cents)&&cents>=0&&cents<=10000000?cents:null;
}
function extractPrice(line){
 // The actual printed KiosTap test sheet has price columns, dividers and
 // terminal OCR artifacts such as "- Torta especial $85.00 =".
 const s=trimDecorations(line)
  .replace(/[.·•_—–=-]{2,}/g,' ')
  .replace(/\s+/g,' ').trim();
 let match=s.match(/^(.{3,130}?)\s+(?:MXN\s*)?[$S]?\s*(\d{1,6}(?:[.,]\d{1,2})?)\s*(?:MXN|pesos)?\s*$/i);
 if(match){
  const name=trimDecorations(match[1]).replace(/[\s.|:]+$/,'').trim();
  const price=numericPrice(match[2]);
  if(price!==null&&name&&/[A-Za-zÁÉÍÓÚÑáéíóúñ]/.test(name)&&!nonProductLine(name))
   return {name,price};
 }
 match=s.match(/^\$?\s*(\d{1,6}(?:[.,]\d{1,2})?)\s*[-:|]\s*(.{3,130})$/);
 if(match){
  const price=numericPrice(match[1]);
  const name=trimDecorations(match[2]);
  if(price!==null&&name&&/[A-Za-zÁÉÍÓÚÑáéíóúñ]/.test(name)&&!nonProductLine(name))
   return {name,price};
 }
 return null;
}
function numberOnly(line){
 const s=trimDecorations(line).replace(/\s*MXN$/i,'').trim();
 if(!/^\$?\s*\d{1,6}(?:[.,]\d{1,2})?$/.test(s))return null;
 return numericPrice(s);
}
function parseText(text,existing=[],options={}){
 const lines=String(text||'').slice(0,65000).split(/\r?\n/)
  .map(cleanedLine).filter(Boolean);
 const existingKeys=new Set((existing||[]).map(x=>norm(x.name)+'|'+norm(x.category||'General')));
 const seen=new Set(),rows=[],warnings=[
  'Reconocimiento OCR gratuito: revisa todos los precios antes de guardar.'
 ];
 const overallConfidence=Number(options.confidence);
 let category='General',matched=0,reviewed=0,joinedColumnRows=0;
 const append=(name,price,index,needsReview=false)=>{
  name=normalizeOCRProductName(name).slice(0,100);
  if(name.length<3||!/[A-Za-zÁÉÍÓÚÑáéíóúñ]/.test(name)||nonProductLine(name))return;
  const k=norm(name)+'|'+norm(category);
  const duplicate=seen.has(k)||existingKeys.has(k);
  const unreliable=needsReview||overallConfidence<60||price===null||price===0||category==='General';
  const include=!duplicate&&!unreliable;
  const status=duplicate?'duplicate':include?'ready':'review';
  rows.push({
   line:index+1,name,category,description:'',price_cents:price,
   available:true,include,status,
   message:duplicate?'El producto ya existe o se repite en el menú':
    price===null?'No se reconoció un precio: escríbelo antes de incluir':
    price===0?'Precio detectado como $0.00: confirma el importe antes de incluir':
    category==='General'?'Categoría no reconocida: selecciona la correcta antes de incluir':
    unreliable?'Lectura dudosa: confirma nombre y precio antes de incluir':
    'Comprueba el precio OCR antes de importar'
  });
  seen.add(k);
 };
 for(let i=0;i<lines.length&&rows.length<MAX_PRODUCTS;i++){
  const line=lines[i];
  if(nonProductLine(line))continue;
  const head=categoryFromLine(line);
  if(head){category=head;continue}
  // Never guess which of two prices belongs to a name. Legacy Tesseract
  // sometimes merged side-by-side products into one OCR text line.
  if((line.match(/(?:[$]\s*)?\d{1,5}[.,]\d{2}\b/g)||[]).length>=2){
   joinedColumnRows++;
   continue;
  }
  let result=extractPrice(line);
  if(result){append(result.name,result.price,i);matched++;continue}
  // On column layouts Tesseract may separate the name and the price.
  const alone=numberOnly(line);
  // In a few photos the price arrives as a separate OCR line before
  // its corresponding product. Recover it conservatively, unselected.
  if(alone!==null&&i+1<lines.length){
   const next=lines[i+1];
   if(next&&!nonProductLine(next)&&!categoryFromLine(next)&&
      extractPrice(next)===null&&numberOnly(next)===null&&
      !/[.!?]$/.test(next)&&/[A-Za-zÁÉÍÓÚÑáéíóúñ]/.test(next)&&
      trimDecorations(next).length<=100){
    append(next,alone,i,true);reviewed++;continue;
   }
  }
  if(alone!==null&&i>0){
   const candidate=lines[i-1];
   if(!nonProductLine(candidate)&&!categoryFromLine(candidate)&&
      extractPrice(candidate)===null&&/[A-Za-zÁÉÍÓÚÑáéíóúñ]/.test(candidate)&&
      trimDecorations(candidate).length<=100){
    append(candidate,alone,i,true);reviewed++;continue
   }
  }
  // If a price is visually present but OCR damaged the separators or units,
  // show a review row with no price rather than putting the entire line as
  // a product with an invented $0.00.
  const priced=/[$]\s*\d{1,6}|[ ]\d{1,6}[.,]\d{1,2}/.test(line);
  if(priced){
   const tentative=trimDecorations(line)
    .replace(/(?:MXN)?\s*[$S]?\s*\d{1,6}(?:[.,]\d{1,2})?.*$/i,'')
    .trim();
   if(tentative.length>=3&&/[A-Za-zÁÉÍÓÚÑáéíóúñ]/.test(tentative)){
    append(tentative,null,i,true);reviewed++;
   }
  }
 }
 // Never turn legal footers, decorative lines or the menu title into a
 // category/product just because OCR could not pair name and price.
 if(!rows.length&&joinedColumnRows)
  throw Error('El OCR mezcló productos de dos columnas. Selecciona «Dos columnas» y vuelve a analizar.');
 if(!rows.length){
  category='General';
  for(let i=0;i<lines.length&&rows.length<20;i++){
   const line=lines[i];
   if(nonProductLine(line))continue;
   const head=categoryFromLine(line);
   if(head){category=head;continue}
   const product=trimDecorations(line);
   if(product.length<4||product.length>100||
      !/[A-Za-zÁÉÍÓÚÑáéíóúñ]/.test(product)||
      /^(?:tel[eé]fono|instagram|facebook|horario|direcci[oó]n|www\.|@)/i.test(product))continue;
   append(product,null,i,true);
  }
  if(rows.length)warnings.push('No fue posible separar nombres y precios: completa los importes manualmente.');
 }
 if(!rows.length)throw Error('No pude leer productos. Prueba una foto más nítida o usa Excel/CSV.');
 if(joinedColumnRows)warnings.push('Se descartaron '+joinedColumnRows+' filas con dos precios mezclados; usa «Dos columnas» para recuperarlas.');
 if(reviewed)warnings.push('Algunos importes no quedaron claros. Están desmarcados hasta que los corrijas.');
 if(rows.length>=MAX_PRODUCTS)warnings.push('El lote se limitó a 200 productos.');
 return {
  rows,total:rows.length,ready_count:rows.filter(r=>r.include).length,
  review_count:rows.filter(r=>r.status==='review').length,
  duplicate_count:rows.filter(r=>r.status==='duplicate').length,
  warnings,engine:'ocr_local',external_ai_used:false,saved:false,
  raw_text:String(text||'').slice(0,65000)
 };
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
/* V31 — Reconstruct columns from OCR coordinates rather than joining
   different product rows on the same baseline. No upload or paid API. */
const PRICE_WITH_CENTS=/(?:[$]\s*)?\d{1,5}[.,]\d{2}\b/;
function splitTsvWords(tsv){
 if(typeof tsv!=='string'||!tsv.includes('left\t'))return [];
 const lines=tsv.trim().split(/\r?\n/);
 const heads=lines.shift().split('\t');
 const id=name=>heads.indexOf(name);
 const fields=['level','page_num','block_num','par_num','line_num','left','top','width','height','text'];
 if(fields.some(name=>id(name)<0))return [];
 return lines.map(line=>{
  const v=line.split('\t'),level=Number(v[id('level')]);
  return {
   level,
   id:[v[id('page_num')],v[id('block_num')],v[id('par_num')],v[id('line_num')]].join(':'),
   x:Number(v[id('left')]),y:Number(v[id('top')]),w:Number(v[id('width')]),h:Number(v[id('height')]),
   text:String(v.slice(id('text')).join('\t')||'').trim()
  };
 }).filter(x=>x.level===5&&x.text&&Number.isFinite(x.x)&&Number.isFinite(x.y)&&Number.isFinite(x.w));
}
function tsvPriceColumns(words,pageWidth){
 let left=0,right=0;
 for(const w of words){
  if(!PRICE_WITH_CENTS.test(w.text)||w.y<0)continue;
  const x=w.x+w.w/2;
  if(x<pageWidth*.50)left++;
  else if(x>pageWidth*.56)right++;
 }
 return {left,right};
}
function twoColumnsFromText(text){
 const lines=String(text||'').split(/\r?\n/);
 let multiplePrices=0;
 for(const line of lines){
  if((line.match(new RegExp(PRICE_WITH_CENTS.source,'g'))||[]).length>=2)multiplePrices++;
 }
 return multiplePrices>=2;
}
function detectColumnLayout({tsv='',text='',pageWidth=0,pdfItems=[]}={}){
 if(pageWidth<=0)return false;
 const words=tsv?splitTsvWords(tsv):[];
 const priceWords=pdfItems.length?
  pdfItems.map(item=>({
   text:String(item.str||''),
   x:Number(item.transform?.[4]||0),
   w:0,y:Number(item.transform?.[5]||0)
  })):words;
 const counts=tsvPriceColumns(priceWords,pageWidth);
 if(counts.left>=2&&counts.right>=2)return true;
 return twoColumnsFromText(text);
}
function columnTextFromTsv(words,width){
 if(!words.length)return null;
 const columns=[[],[]];
 for(const w of words){
  columns[w.x+w.w/2<width/2?0:1].push(w);
 }
 return columns.map(column=>{
  if(!column.length)return '';
  // Tesseract frequently assigns prices to a DIFFERENT block than the
  // product names printed on the same baseline. The old block/line IDs
  // therefore put "$95.00" on the line BEFORE "Guacamole" (actual test).
  // Combine by visual y position, then order words from left to right.
  const heights=column.map(w=>Number(w.h)||14).filter(h=>h>0).sort((a,b)=>a-b);
  const median=heights[Math.floor(heights.length/2)]||14;
  const tolerance=Math.max(3,Math.min(12,median*.48));
  const bands=[];
  for(const word of [...column].sort((a,b)=>(a.y+a.h/2)-(b.y+b.h/2)||a.x-b.x)){
   const mid=word.y+(Number(word.h)||median)/2;
   let group=bands.find(g=>Math.abs(g.mid-mid)<=tolerance);
   if(!group){group={mid,words:[]};bands.push(group)}
   group.words.push(word);
   group.mid=group.words.reduce((sum,w)=>sum+w.y+(w.h||median)/2,0)/group.words.length;
  }
  return bands.sort((a,b)=>a.mid-b.mid).map(group=>
   group.words.sort((a,b)=>a.x-b.x).map(item=>item.text).join(' ')
  ).filter(Boolean).join('\n');
 });
}
function croppedColumnCanvas(canvas,index){
 const split=Math.floor(canvas.width/2);
 const left=index===0?0:split;
 const width=index===0?split:canvas.width-split;
 if(width<=10)throw Error('Imagen demasiado estrecha para separar columnas');
 const crop=root.document.createElement('canvas');
 crop.width=width;crop.height=canvas.height;
 const ctx=crop.getContext('2d');
 if(!ctx)throw Error('No fue posible separar las columnas del menú');
 ctx.fillStyle='#fff';ctx.fillRect(0,0,width,canvas.height);
 ctx.drawImage(canvas,left,0,width,canvas.height,0,0,width,canvas.height);
 return crop;
}
function pageColumnTexts(items,width){
 const left=[],right=[];
 for(const it of items||[]){
  const x=Number(it.transform?.[4]||0);
  if(x<width/2)left.push(it);
  else right.push(it);
 }
 return [pdfLines(left),pdfLines(right)];
}
function combineScannedParts(parts,existing=[]){
 const all=[],warnings=[],known=[...(existing||[])];
 let multi=false;
 for(const part of parts){
  if(!part?.text?.trim())continue;
  const parsed=parseTextSafely(part.text,known,Number.isFinite(part.confidence)?part.confidence:90);
  if(!parsed.rows?.length)continue;
   if(Number.isFinite(part.confidence)&&part.confidence<60&&!warnings.some(v=>v.includes('baja confianza')))
    warnings.push('La lectura OCR tiene baja confianza. Revisa cada producto con el original antes de incluirlo.');
  multi=multi||!!part.multicolumn;
  for(const row of parsed.rows){
   if(all.length>=MAX_PRODUCTS)break;
   const candidate={...row,line:all.length+1};
   if(part.multicolumn&&candidate.status!=='duplicate'){
    candidate.status='review';
    candidate.include=false;
    candidate.message='Menú en dos columnas: verifica nombre, categoría y precio antes de incluir';
   }
   all.push(candidate);
   known.push({name:candidate.name,category:candidate.category});
  }
 }
 if(!all.length)throw Error('No pude identificar productos. Intenta otra foto o selecciona el diseño de columnas.');
 if(multi)warnings.push('Detecté dos columnas. Se analizaron por separado y todos los productos quedaron pendientes de revisión.');
 if(all.length>=MAX_PRODUCTS)warnings.push('Máximo de 200 productos por lote');
 return {
  rows:all,total:all.length,ready_count:all.filter(x=>x.include).length,
  review_count:all.filter(x=>x.status==='review').length,
  duplicate_count:all.filter(x=>x.status==='duplicate').length,
  warnings,engine:'ocr_local',external_ai_used:false,saved:false,
  raw_text:parts.map(part=>'['+(part.label||'Página')+']\n'+(part.text||'')).join('\n\n').slice(0,65000),
  multi_column_detected:multi
 };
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
async function scanFile(file,{onProgress=()=>{},signal=null,existing=[],layout='auto'}={}){
 if(!file||!file.size)throw Error('Selecciona una foto o un PDF');
 if(file.size>MAX_BYTES)throw Error('Máximo 6 MB por archivo');
 const pdf=/\.pdf$/i.test(file.name||'')||file.type==='application/pdf';
 const picture=/\.(jpe?g|png|webp|heic|heif)$/i.test(file.name||'')||file.type.startsWith('image/');
 if(!pdf&&!picture)throw Error('Solo se admiten JPG, PNG, WebP, HEIC y PDF');
 if(!['auto','single','two'].includes(layout))throw Error('Diseño de columnas no válido');
 ensureActive(signal);
 let worker=null,documentTask=null,pdfDoc=null;
 const ensureWorker=async()=>{
  if(worker)return worker;
  onProgress('Descargando OCR gratuito…');
  const tesseract=await loadScript(TESSERACT_SRC,'Tesseract');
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
 const parts=[];
 async function scanCanvas(canvas,label){
  ensureActive(signal);
  const engine=await ensureWorker();
  // Tesseract 6 disables TSV by default. Enable only its small word-position
  // output, which allows column rebuilding without another network request.
  const result=await engine.recognize(canvas,{}, {tsv:true});
  ensureActive(signal);
  const data=result?.data||{};
  const confidence=Number(data.confidence)||0;
  const fullText=String(data.text||'');
  const multi=layout==='two'||(
   layout==='auto'&&detectColumnLayout({
    tsv:data.tsv,text:fullText,pageWidth:canvas.width
   })
  );
  if(!multi){
   parts.push({text:fullText,confidence,label,multicolumn:false});
   return;
  }
  onProgress('Separando las dos columnas de '+label+'…');
  const tsvParts=layout==='auto'?
   columnTextFromTsv(splitTsvWords(data.tsv),canvas.width):null;
  // Reuse the same OCR pass when its word coordinates reconstruct
  // meaningful products on both sides; otherwise crop each column before
  // recognizing again (especially useful for user-forced two-column mode).
  const enoughTsv=tsvParts?.length===2&&tsvParts.every(x=>parseTextSafely(x,[],confidence).rows?.length>=2);
  if(enoughTsv){
   parts.push(
    {text:tsvParts[0],confidence,label:label+' · izquierda',multicolumn:true},
    {text:tsvParts[1],confidence,label:label+' · derecha',multicolumn:true}
   );
   return;
  }
  for(let side=0;side<2;side++){
   ensureActive(signal);
   onProgress('Leyendo columna '+(side+1)+'/2 de '+label+'…');
   const crop=croppedColumnCanvas(canvas,side);
   try{
    const block=await engine.recognize(crop);
    ensureActive(signal);
    parts.push({
     text:String(block?.data?.text||''),
     confidence:Number(block?.data?.confidence)||0,
     label:label+(side===0?' · izquierda':' · derecha'),
     multicolumn:true
    });
   }finally{crop.width=0;crop.height=0}
  }
 }
 try{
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
    try{
     const textContent=await page.getTextContent();
     const items=textContent?.items||[];
     const selectable=pdfLines(items);
     const pageWidth=page.getViewport?.({scale:1})?.width||612;
     const isTwo=layout==='two'||(
      layout==='auto'&&detectColumnLayout({
       pdfItems:items,text:selectable,pageWidth
      })
     );
     const pageTexts=isTwo?pageColumnTexts(items,pageWidth):[selectable];
     const hasSelectable=pageTexts.some(text=>parseTextSafely(text,[],90).rows?.length>0);
     if(hasSelectable){
      onProgress('Página '+i+'/'+pdfDoc.numPages+': texto leído por '+(isTwo?'columnas':'página'));
      for(let col=0;col<pageTexts.length;col++){
       parts.push({text:pageTexts[col],confidence:90,multicolumn:isTwo,
        label:'Página '+i+(isTwo?(col===0?' · izquierda':' · derecha'):'')});
      }
     }else{
      onProgress('Página '+i+'/'+pdfDoc.numPages+': reconociendo escaneo…');
      const canvas=await pdfCanvas(page);
      try{await scanCanvas(canvas,'Página '+i)}
      finally{canvas.width=0;canvas.height=0}
     }
    }finally{page.cleanup?.()}
   }
  }else{
   onProgress('Preparando imagen…');
   const canvas=await imageCanvas(file);
   try{await scanCanvas(canvas,'Foto')}
   finally{canvas.width=0;canvas.height=0}
  }
  ensureActive(signal);
  const preview=combineScannedParts(parts,existing);
  preview.warnings.unshift(pdf?
   'PDF procesado en este dispositivo: revisa nombres y precios antes de guardar.':
   'Foto procesada en este dispositivo: revisa nombres y precios antes de guardar.');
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
function parseTextSafely(text,existing,confidence=90){
 const score=Number(confidence);
 try{return parseText(text,existing,{confidence:Number.isFinite(score)?score:90})}
 catch{return {ready_count:0}}
}
root.KiosTapMenuOCR=Object.freeze({scanFile,parseText,parseTextSafely,
  sourceVersion:'31',thirdParty:{tesseract:TESSERACT_SRC,pdfjs:PDF_SRC}});
})(typeof window!=='undefined'?window:globalThis);
