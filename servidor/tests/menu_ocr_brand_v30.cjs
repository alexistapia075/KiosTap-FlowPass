/* V30 regression from Safari screenshot: fake brand "A Kiostar" is not
   a category; isolated "s" before Limonada is not part of a product name. */
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=path.join(__dirname,'../web');
const js=fs.readFileSync(path.join(root,'menu_ocr_free_v28.js'),'utf8');
const ui=fs.readFileSync(path.join(root,'premium_online.js'),'utf8');
const html=fs.readFileSync(path.join(root,'premium_online.html'),'utf8');
new Function('window',js);new Function(ui);
const browser={};new Function('window',js)(browser);
const parse=browser.KiosTapMenuOCR.parseText;
assert.equal(browser.KiosTapMenuOCR.sourceVersion,'31');
assert(html.includes('data-ui-revision="68"'));
assert(html.includes('/menu_ocr_free_v28.js?v=31-1'));
assert(html.includes('/premium_online.js?v=125-saldo'));
assert(ui.includes("SIMPLE_MODE?'Operación':'Business Studio · Clásico'"));
const photoLines=[
 'MENÚ DE PRUEBA',
 'A Kiostar',
 'BEBIDAS',
 '- Café americano $50.00 =',
 '- Agua de horchata $35.00 =',
 '- s Limonada mineral $48.00 =',
 'COMIDAS',
 '- Torta especial $85.00 =',
 'POSTRES',
 'Flan casero $55.00',
 'Menú ficticio - Precios Enmxn'
].join('\n');
const p=parse(photoLines,[],{confidence:91});
assert.deepEqual(p.rows.map(r=>r.name),[
 'Café americano','Agua de horchata','Limonada mineral',
 'Torta especial','Flan casero'
]);
assert.deepEqual(p.rows.map(r=>r.category),[
 'Bebidas','Bebidas','Bebidas','Comidas','Postres'
]);
assert.deepEqual(p.rows.map(r=>r.price_cents),[5000,3500,4800,8500,5500]);
assert.equal(p.ready_count,5);
assert(!p.rows.some(r=>/Kiostar/i.test(r.name+' '+r.category)));
const unrecognized=parse('A KIOSTAR\nAgua de horchata $35.00\ns Limonada mineral $48.00',[],{confidence:91});
assert.deepEqual(unrecognized.rows.map(r=>r.name),['Agua de horchata','Limonada mineral']);
assert.deepEqual(unrecognized.rows.map(r=>r.category),['General','General']);
assert.equal(unrecognized.ready_count,0,'Missing category must not be silently auto-imported');
assert(unrecognized.rows.every(r=>r.status==='review'));
const uncertain=parse('EXPERIENCIA PREMIUM\nBEBI DAS\nLimonada mineral $48.00',[],{confidence:92});
assert.equal(uncertain.rows[0].category,'Bebidas');
assert.equal(uncertain.rows[0].name,'Limonada mineral');
const spaced=parse('K I O S T A P\nSUSHI ESPECIAL\nS Limonada mineral $48.00',[],{confidence:90});
assert.equal(spaced.rows[0].category,'General');
assert.equal(spaced.rows[0].status,'review');
const already=parse('BEBIDAS\ns Limonada mineral $48.00',[
 {name:'Limonada mineral',category:'Bebidas'}
],{confidence:90});
assert.equal(already.duplicate_count,1,'Corrected names must still deduplicate');
const noPrice=parse('BEBIDAS\nLimonada mineral',[],{confidence:70});
assert.equal(noPrice.rows[0].price_cents,null);
assert.equal(noPrice.rows[0].include,false);
console.log('OCR_V30_BRAND_CATEGORY_AND_STRAY_PREFIX_OK');
