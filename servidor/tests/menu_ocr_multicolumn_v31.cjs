/* V31: simulated two-column menu regression against the exact 39-item
   BRISA & FUEGO test fixture. Does not upload or save any products. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const rootPath=path.join(__dirname,'../web');
const core=fs.readFileSync(path.join(rootPath,'menu_ocr_free_v28.js'),'utf8');
const ui=fs.readFileSync(path.join(rootPath,'premium_online.js'),'utf8');
const html=fs.readFileSync(path.join(rootPath,'premium_online.html'),'utf8');
new Function('window',core);new Function(ui);
assert(html.includes('/menu_ocr_free_v28.js?v=31-1'));
assert(html.includes('/premium_online.js?v=125-saldo'));
assert(html.includes('data-ui-revision="68"'));
assert(ui.includes('name="layout"'));
assert(ui.includes("layout:form.elements.namedItem('layout')?.value||'auto'"));
assert(ui.includes("SIMPLE_MODE?'Operación':'Business Studio · Clásico'"));
const LEFT1=[
 ['ENTRADAS',[
  ['Guacamole con totopos',9500],['Queso fundido con chistorra',13500],
  ['Papas gajo al romero',7900],['Esquites de temporada',6800],['Croquetas de elote',9200]
 ]],
 ['ENSALADAS',[
  ['Ensalada mediterránea',14900],['César con pollo',16500],
  ['Bowl de quinoa',15900],['Ensalada de betabel',13200]
 ]]
];
const RIGHT1=[
 ['PLATOS FUERTES',[
  ['Hamburguesa de la casa',18900],['Rib eye a la parrilla',36500],
  ['Pechuga al limón',19800],['Pasta Alfredo con camarón',22500],
  ['Salmón con ajonjolí',28500],['Risotto de hongos',23900]
 ]],
 ['TACOS',[
  ['Tacos de arrachera (3 pzas)',16800],['Tacos de pastor (4 pzas)',11200],
  ['Tacos de camarón (3 pzas)',17900],['Tacos de setas (3 pzas)',12500]
 ]]
];
const LEFT2=[
 ['BEBIDAS',[
  ['Agua de horchata',4200],['Limonada mineral',5500],
  ['Té helado de durazno',4900],['Jugo verde',6200],
  ['Refresco de lata',3800],['Agua natural',3000]
 ]],
 ['CAFÉS',[
  ['Espresso doble',4900],['Latte de vainilla',6800],
  ['Capuchino',6200],['Cold brew',7500]
 ]]
];
const RIGHT2=[
 ['POSTRES',[
  ['Cheesecake de frutos rojos',9900],['Brownie con helado',10900],
  ['Flan de vainilla',7800],['Tiramisú de la casa',11200],
  ['Panqué de plátano',7600]
 ]],
 ['CÓCTELES',[
  ['Mojito de maracuyá',14500],['Margarita de tamarindo',16500],
  ['Gin de frutos rojos',18900],['Spritz de toronja',17500],
  ['Piña colada sin alcohol',12500]
 ]]
];
const expected1=[...LEFT1.flatMap(g=>g[1]),...RIGHT1.flatMap(g=>g[1])];
const expected2=[...LEFT2.flatMap(g=>g[1]),...RIGHT2.flatMap(g=>g[1])];
assert.equal(expected1.length,19);assert.equal(expected2.length,20);
function transcript(group){
 return group.map(([category,entries])=>category+'\n'+
  entries.map(([name,price])=>name+' $'+(price/100).toFixed(2)).join('\n')).join('\n');
}
function sourceRows(groups,side,width,page=1){
 const output=[],xName=side===0?Math.round(width*.12):Math.round(width*.54);
 const xPrice=side===0?Math.round(width*.42):Math.round(width*.83);
 const spacing=side===0?54:50;
 let y=155,serial=1;
 for(const [category,entries] of groups){
  output.push({text:category,x:xName,y,group:serial++});
  y+=spacing*.6;
  for(const [name,price] of entries){
   output.push({text:name,x:xName,y,group:serial});
   output.push({text:(price/100).toFixed(2),x:xPrice,y,group:serial});
   serial++;y+=spacing;
  }
  y+=20;
 }
 return output;
}
function makeTsv(left,right,width){
 const head='level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext';
 const rows=[head];
 for(const [side,groups] of [[0,left],[1,right]]){
  const items=sourceRows(groups,side,width);
  for(const item of items){
   const words=item.text.split(/\s+/);
   let x=item.x;
   for(let j=0;j<words.length;j++){
    const word=words[j];
    const priceFragment=/^\d{1,5}[.,]\d{2}$/.test(item.text);
    rows.push([5,1,side+(priceFragment?3:1),1,item.group,j+1,x,Math.round(item.y-(priceFragment?4:0)),word.length*9,18,95,word].join('\t'));
    x+=word.length*9+8;
   }
  }
 }
 return rows.join('\n');
}
function pdfItems(left,right,width){
 const items=[];
 for(const [side,groups] of [[0,left],[1,right]]){
  for(const word of sourceRows(groups,side,width)){
   items.push({str:word.text,transform:[1,0,0,1,word.x,820-word.y]});
  }
 }
 return items;
}
function joinedFakeText(left,right){
 const a=transcript(left).split('\n'),b=transcript(right).split('\n');
 return Array.from({length:Math.max(a.length,b.length)},(_,i)=>
  [a[i]||'',b[i]||''].filter(Boolean).join('  ')).join('\n');
}
const runtime={
 setTimeout,clearTimeout,
 URL:{createObjectURL(){return 'blob:private'},revokeObjectURL(){}},
 document:{
  head:{appendChild(script){
   if(script.src.includes('tesseract.js'))runtime.Tesseract=tesseract;
   else if(script.src.includes('pdf.min.js'))runtime.pdfjsLib=pdfjs;
   Promise.resolve().then(()=>script.onload());
  }},
  createElement(tag){
   if(tag==='script')return {src:'',onload:null,onerror:null,remove(){}};
   if(tag==='canvas'){
    const canvas={width:0,height:0};
    canvas.getContext=()=>({fillRect(){},drawImage(){},set fillStyle(v){}});
    return canvas;
   }
  }
 },
 Image:class {naturalWidth=2300;naturalHeight=3130;set src(url){Promise.resolve().then(()=>this.onload())}}
};
let calls=0,workers=0,ends=0;
let tsvPage=0;
const tesseract={async createWorker(){
 workers++;return {
  async recognize(canvas,opts,outputs){
   calls++;
   assert(canvas.width>1000);
   assert(outputs?.tsv===true);
   const page=tsvPage===0?0:1;
   const left=page===0?LEFT1:LEFT2,right=page===0?RIGHT1:RIGHT2;
   return {data:{text:joinedFakeText(left,right),tsv:makeTsv(left,right,canvas.width),confidence:96}};
  },
  terminate(){ends++}
 }
}};
const pdfjs={
 GlobalWorkerOptions:{},
 getDocument({data}){
  assert(data instanceof Uint8Array);
  return {promise:Promise.resolve({
   numPages:2,
   async getPage(index){
    const left=index===1?LEFT1:LEFT2,right=index===1?RIGHT1:RIGHT2;
    return {
     getViewport:({scale})=>({width:595*scale,height:842*scale}),
     async getTextContent(){return {items:pdfItems(left,right,595)}},
     cleanup(){}
    };
   },
   async destroy(){}
  })}
 }
};
new Function('window',core)(runtime);
const api=runtime.KiosTapMenuOCR;
assert.equal(api.sourceVersion,'31');
(async()=>{
 const file={name:'menu-complejo.jpg',type:'image/jpeg',size:800000};
 const photo=await api.scanFile(file);
 assert.equal(photo.total,19,'The first 2-column image should detect all 19 products');
 assert.equal(photo.ready_count,0,'Two-column OCR must not auto-select products');
 assert.equal(photo.review_count,19);
 assert.equal(photo.multi_column_detected,true);
 assert.deepEqual(photo.rows.map(x=>[x.name,x.price_cents]),expected1);
 assert.deepEqual(photo.rows.map(x=>x.category),[
  ...Array(5).fill('Entradas'),...Array(4).fill('Ensaladas'),
  ...Array(6).fill('Platos fuertes'),...Array(4).fill('Tacos')
 ]);
 assert(!photo.rows.some(x=>/Guacamole.*Hamburguesa|Queso.*Rib eye/i.test(x.name)));
 assert.equal(calls,1,'Use TSV word coordinates to avoid three OCR passes');
 // A real Tesseract invocation placed prices in separate blocks, slightly
 // higher than names. Our fixture deliberately uses those two distortions.
 const preceding=api.parseText('ENTRADAS\n$ 95.00\nGuacamole con totopos',[],{confidence:92});
 assert.equal(preceding.rows.length,1);
 assert.equal(preceding.rows[0].name,'Guacamole con totopos');
 assert.equal(preceding.rows[0].price_cents,9500);
 assert.equal(preceding.rows[0].include,false,'Preceding OCR price requires manual review');
 const poor=api.parseTextSafely('ENTRADAS\nGuacamole con totopos $95.00',[],25);
 assert.equal(poor.rows.length,1);
 assert.equal(poor.rows[0].status,'review','Low-confidence OCR must be unselected');
 assert.equal(poor.rows[0].include,false,'Never automatically include low-confidence OCR');
 const clear=api.parseTextSafely('ENTRADAS\nGuacamole con totopos $95.00',[],95);
 assert.equal(clear.rows[0].include,true,'Clear one-column OCR can be selected');
 assert(ui.includes('data-op="menu-visual-mark-reviewed"'));
 assert(ui.includes("card.dataset.aiStatus==='duplicate'"));

 assert.equal(workers,1);assert.equal(ends,1);
 const document={name:'menu-complejo.pdf',type:'application/pdf',size:80000,
  async arrayBuffer(){return new Uint8Array([37,80,68,70]).buffer}};
 const pdf=await api.scanFile(document);
 assert.equal(pdf.total,39,'Two-page two-column text PDF should yield all 39 products');
 assert.equal(pdf.ready_count,0);
 assert.equal(pdf.review_count,39);
 assert.equal(pdf.multi_column_detected,true);
 assert.deepEqual(pdf.rows.map(x=>[x.name,x.price_cents]),[...expected1,...expected2]);
 assert.equal(calls,1,'Digital PDF must not trigger OCR image recognition');
 assert.equal(pdf.rows.filter(r=>r.category==='Postres').length,5);
 assert(!pdf.rows.some(r=>/PERSONALIZA TU PLATO|pollo extra|queso extra/i.test(r.name)));
 const addons=api.parseText('ENTRADAS\nGuacamole con totopos $95.00\nPERSONALIZA TU PLATO\nAñade pollo +$45\nQueso extra +$25',[],{confidence:90});
 assert.equal(addons.total,1,'Add-ons should not become independent dishes');
 assert(pdf.warnings.some(w=>w.includes('dos columnas')));
 // Force a manual single-column parse should reject mixed-row prices
 // rather than produce a false name/price pairing.
 assert.throws(()=>api.parseText(
  'ENTRADAS PLATOS FUERTES\nGuacamole con totopos $95.00 Hamburguesa de la casa $189.00\n'+
  'Queso fundido con chistorra $135.00 Rib eye a la parrilla $365.00',
  [],{confidence:95}),/dos columnas/i);
 console.log('OCR_V31_TWO_COLUMNS_19_AND_39_OK');
})().catch(e=>{console.error(e);process.exitCode=1});
