/* Node-only WCAG and page-link regression, no live data or browser account. */
'use strict';
const fs=require('fs'),vm=require('vm'),assert=require('assert'),path=require('path');
const web=path.resolve(__dirname,'../web');
const style={values:{},setProperty(k,v){this.values[k]=v;}};
const sandbox={document:{documentElement:{style}}};
sandbox.globalThis=sandbox;
vm.createContext(sandbox);
const source=fs.readFileSync(path.join(web,'brand_contrast_v21.js'),'utf8');
vm.runInContext(source,sandbox);
const api=sandbox.KiosTapBrand;
assert(api&&typeof api.apply==='function');
for(const hex of ['#ffffff','#fefefe','#ffff00','#f6efd6','#ffe5f3','#c6f7e5','#dfe9f2','#ff0000','#ed9b3f','#808080','#777777','#555555','#000000','#003d30','#0492a1','#123e36','#deffa9','#0000ff']){
 const palette=api.palette(hex);
 assert(palette.contrast>=4.5,hex+' button foreground insufficient: '+palette.contrast);
 assert(palette.inkContrast>=5.5,hex+' light surface text insufficient: '+palette.inkContrast);
 assert.strictEqual(api.apply(hex).brand,hex);
 assert.strictEqual(style.values['--brand'],hex);
 assert.strictEqual(style.values['--brand-on'],palette.onBrand);
 assert.strictEqual(style.values['--brand-ink'],palette.ink);
}
assert.strictEqual(api.palette('javascript:alert(1)').brand,'#177b62');
const premium=fs.readFileSync(path.join(web,'premium_online.html'),'utf8');
const qr=fs.readFileSync(path.join(web,'pedido.html'),'utf8');
const operator=fs.readFileSync(path.join(web,'flowpass_panel.html'),'utf8');
const turn=fs.readFileSync(path.join(web,'flowpass_cliente.html'),'utf8');
const booking=fs.readFileSync(path.join(web,'flowpass_reservar.html'),'utf8');
assert(premium.includes('/brand_contrast_v21.js?v=21'));
assert(qr.includes('/brand_contrast_v21.js?v=21'));
assert(premium.includes('/brand_contrast_v21.css?v=21'));
assert(qr.includes('/brand_contrast_v21.css?v=21'));
assert(operator.includes('id="fp21-menu-toggle"'));
assert(operator.includes('id="fp21-sidebar"'));
assert(operator.includes('id="fp21-close"'));
assert(operator.includes('id="fp21-scrim"'));
assert(turn.includes('/flowpass_prismatic_v21.css?v=21'));
assert(operator.includes('<style>/* flowpass_prismatic_v21.css */'));
assert(operator.includes("openBtn.addEventListener('click',()=>toggle(!isOpen(),true))"));
assert(booking.includes('data-kt-surface="booking"')&&booking.includes('data-booking-ui='));
assert.strictEqual((operator.match(/<style\b/g)||[]).length,(operator.match(/<\/style>/g)||[]).length);
for(const page of [operator,turn,booking,premium,qr]){
 for(const match of page.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)){
  if(match[1])new Function(match[1]);
 }
}
new Function(fs.readFileSync(path.join(web,'flowpass_prismatic_v21.js'),'utf8'));
new Function(fs.readFileSync(path.join(web,'premium_online.js'),'utf8'));
console.log('BRAND_CONTRAST_FLOWPASS_V21_OK');
