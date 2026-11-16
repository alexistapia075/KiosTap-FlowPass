/* V29: real screenshot-derived OCR-text regression (synthetic transcript).
   This test does not send data to the server or perform product imports. */
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const folder=path.join(__dirname,'../web');
const ocr=fs.readFileSync(path.join(folder,'menu_ocr_free_v28.js'),'utf8');
const ui=fs.readFileSync(path.join(folder,'premium_online.js'),'utf8');
const html=fs.readFileSync(path.join(folder,'premium_online.html'),'utf8');
const css=fs.readFileSync(path.join(folder,'menu_import_v26.css'),'utf8');
new Function('window',ocr);new Function(ui);
const browser={};new Function('window',ocr)(browser);
const parse=browser.KiosTapMenuOCR.parseText;
assert.equal(browser.KiosTapMenuOCR.sourceVersion,'31');
assert(html.includes('/menu_ocr_free_v28.js?v=31-1'));
assert(html.includes('/premium_online.js?v=20261116-simple-v32-contrast1'));
assert(html.includes('data-ui-revision="31"'));
assert(ui.includes('Ver texto detectado por el OCR'));
assert(ui.includes('placeholder="Precio pendiente"'));
assert(css.includes('.kt-ocr-source'));
const simulatedScan=[
 '—— MENÚ DE PRUEBA ——',
 'K I O S T A P',
 '—— BEBIDAS ——',
 '- Café americano $50.00 =',
 '- Agua de horchata $35.00 =',
 '- Limonada mineral $48.00 =',
 '—— COMIDAS ——',
 '- Torta especial $85.00 =',
 '- Hamburguesa clásica $120.00 =',
 '- Ensalada fresca $95.00 =',
 '—— POSTRES ——',
 '- Flan casero $55.00 =',
 '- Pastel de chocolate $70.00 =',
 '—— Menú Ficticio - Precios Enmxn ——'
].join('\n');
const result=parse(simulatedScan,[],{confidence:92});
assert.equal(result.total,8);
assert.equal(result.ready_count,8);
assert.equal(result.duplicate_count,0);
assert.deepEqual(result.rows.map(p=>p.name),[
 'Café americano','Agua de horchata','Limonada mineral',
 'Torta especial','Hamburguesa clásica','Ensalada fresca',
 'Flan casero','Pastel de chocolate'
]);
assert.deepEqual(result.rows.map(p=>p.category),[
 'Bebidas','Bebidas','Bebidas','Comidas','Comidas','Comidas','Postres','Postres'
]);
assert.deepEqual(result.rows.map(p=>p.price_cents),[
 5000,3500,4800,8500,12000,9500,5500,7000
]);
assert(!result.rows.some(p=>/ficticio|enmxn|kiostap|^-\s*$/i.test(p.name+' '+p.category)));
const referenceOCR=[
 'NY','MENÚ DE PRUEBA','KIOSTAP','BEBIDAS',
 'Café americano $50.00','Agua de horchata $35.00','Limonada mineral $48.00',
 'COMIDAS','Torta especial $85.00','Hamburguesa clásica $120.00',
 'Ensalada fresca $95.00','POSTRES','Flan casero $55.00',
 'Pastel de chocolate $70.00','MENÚ FICTICIO - PRECIOS EN MXN'
].join(String.fromCharCode(10));
const reference=parse(referenceOCR,[],{confidence:92});
assert.equal(reference.total,8,'Real photo OCR transcript should produce exactly eight items');
assert.deepEqual(reference.rows.map(x=>x.price_cents),result.rows.map(x=>x.price_cents));
const repeat=parse(simulatedScan,[{name:'Torta especial',category:'Comidas'}],{confidence:92});
assert.equal(repeat.duplicate_count,1);
assert.equal(repeat.ready_count,7);
const doubtful=parse('COMIDAS\n- Torta especial $85.00 =',[],{confidence:31});
assert.equal(doubtful.rows[0].status,'review');
assert.equal(doubtful.rows[0].include,false);
const free=parse('COMIDAS\nHamburguesa clásica $0.00 =',[],{confidence:91});
assert.equal(free.rows[0].status,'review','Zero-price OCR must be reviewed');
assert.equal(free.rows[0].include,false);
const columns=parse('COMIDAS\nTorta especial\n$85.00\nHamburguesa clásica\n$120.00',[],{confidence:91});
assert.deepEqual(columns.rows.map(x=>x.price_cents),[8500,12000]);
assert(columns.rows.every(x=>x.include===false),'Ambiguous split-column OCR must be reviewed');
assert.throws(()=>parse('MENÚ DE PRUEBA\nK I O S T A P\n— Menú Ficticio - Precios Enmxn —',[],{confidence:95}),/No pude leer productos/);
assert.throws(()=>parse('',[],{}),/No pude leer productos/);
const decorated=parse('BEBIDAS\n- Café americano 50.00 =\nCOMIDAS\n- Torta especial 85,50 =',[],{confidence:88});
assert.deepEqual(decorated.rows.map(x=>x.price_cents),[5000,8550]);
assert.deepEqual(decorated.rows.map(x=>x.category),['Bebidas','Comidas']);
console.log('PHOTO_MENU_OCR_V29_SCREENSHOT_REGRESSION_OK');
