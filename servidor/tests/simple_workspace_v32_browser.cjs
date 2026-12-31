/* Simple V32 browser check, mocks all API calls; no live orders or payments. */
'use strict';
const {chromium,webkit}=require('playwright');
const fs=require('node:fs'),path=require('node:path');
const assert=require('node:assert/strict');
const BASE='http://127.0.0.1:8765';
const html=fs.readFileSync(path.join(__dirname,'../web/premium_online.html'),'utf8');
async function run(type){
 const browser=await type.launch({headless:true});
 try{
  const context=await browser.newContext({viewport:{width:390,height:844},hasTouch:true,serviceWorkers:'block'});
  await context.addCookies([{name:'kt_csrf',value:'test-cookie-only',url:BASE}]);
  const page=await context.newPage();
  await page.addInitScript(()=>sessionStorage.setItem('mesa-v093-token','test-session'));
  // Mirror the FastAPI routes when running under python -m http.server.
  for(const path of ['/','/simple','/classic'])
   await page.route(BASE+path,r=>r.fulfill({contentType:'text/html',body:html}));
  await page.route('**/menu-preview?**',route=>route.fulfill({contentType:'text/html',body:fs.readFileSync(path.join(__dirname,'../web/pedido.html'),'utf8')}));
  await page.route('**/api/**',async route=>{
   const req=route.request(),url=new URL(req.url()),p=url.pathname;
   const reply=(data,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(data)});
   if(p==='/api/businesses/simple-tenant/menu-widgets')return reply({menu_widgets:req.postData()});
   if(p==='/api/public/simple-test')return reply({business:{name:'Negocio Simple',slug:'simple-test',color:'#116955'},products:[{id:'cafe',name:'Café de la casa',category:'Bebidas',price_cents:4500,available:true,extras:[]}]});
   if(p==='/api/loyalty/simple-test')return reply({program:{active:true,stamps:true,visits:8}});
   if(p==='/api/health')return reply({mode:'pilot'});
   if(p==='/api/me')return reply({user:{id:'simple-owner',display_name:'Prueba',is_platform_admin:false},businesses:[{id:'simple-tenant',name:'Negocio Simple',slug:'simple-test',color:'#177b62',role:'owner'}]});
   if(p==='/api/businesses/simple-tenant/modules')return reply({orders:{enabled:true},flowpass:{enabled:false},plan:{},navigation:['services','dashboard','orders','catalog','cashier','kitchen','history','products','staff','settings','audit']});
   if(p==='/api/businesses/simple-tenant/orders')return reply({orders:[]});
   if(p==='/api/businesses/simple-tenant/shift')return reply({shift:null});
   if(p==='/api/businesses/simple-tenant/tables')return reply({tables:[{id:'table-1',name:'Mesa 1',active:true}]});
   if(p==='/api/businesses/simple-tenant/products')return reply({products:[
    {id:'cafe',name:'Café',category:'Bebidas',price_cents:4500,available:true,extras:[]},
    {id:'torta',name:'Torta',category:'Comidas',price_cents:8500,available:true,extras:[]}
   ]});
   if(p.endsWith('/finance/summary'))return reply({date:'2026-12-29',current_date:'2026-12-29',by_method:[{method:'cash',gross_cents:5000}]});
   if(p.endsWith('/finance/trends'))return reply({from:'2026-12-28',until:'2026-12-29',series:['2026-12-28','2026-12-29'].map(date=>({date,gross_cents:5000,net_sales_cents:5000,expenses_cents:0}))});
   return reply({});
  });
  const initialOrders=page.waitForResponse(r=>r.url().endsWith('/simple-tenant/orders')&&r.ok());
  await page.goto(BASE+'/simple',{waitUntil:'domcontentloaded'});
  await initialOrders;
  await page.waitForLoadState('networkidle');
  await page.evaluate(()=>document.fonts.ready.then(()=>true));
  await page.locator('.kt32-home').waitFor({state:'visible',timeout:16000});
  assert(await page.locator('body').evaluate(el=>el.classList.contains('kt-simple-v32')));
  assert.equal(await page.locator('.mobile-bottom:visible').count(),1,'One mobile dock for operation');
  assert.equal(await page.locator('.kt33-actions > .kt32-action').count(),2);
  for(const label of ['Venta rápida','Gasto rápido'])
   assert(await page.locator('.kt33-actions').innerText().then(t=>t.includes(label)));
  assert(await page.locator('.kt32-home [data-op="run-new"]').isVisible());
  assert.equal(await page.locator('.kt-run-tabs button').count(),4,'Todos and three active stages');
  await page.locator('[data-op="simple-filter"][data-filter="unpaid"]').tap();
  await page.locator('[data-filter="unpaid"][aria-pressed="true"]').waitFor({state:'visible',timeout:5000}).catch(async err=>{
   console.error(await page.locator('.kt-run-tabs').innerText(),await page.locator('#kt33-live-list').innerText());
   throw err;
  });
  await page.locator('#kt33-live-list .kt-run-empty').waitFor({state:'visible'});
  assert(await page.locator('#kt33-live-list').innerText().then(t=>t.includes('Sin pedidos en esta etapa.')));
  await page.locator('[data-op="simple-filter"][data-filter="unpaid"]').tap();
  await page.locator('.kt33-settings > summary').click();
  await page.locator('.kt33-settings-panel #connection').waitFor({state:'visible'});
  await page.locator('.topbar-actions > .kt39-sound-slot #kt-v4-sound-toggle').waitFor({state:'visible'});
  assert(await page.locator('#kt-v4-sound-toggle').getAttribute('aria-label'),'Sound button must stay accessible');
  assert.equal(await page.locator('.topbar-actions > .kt33-settings').count(),1,'One settings icon in header');
  await page.locator('.kt33-settings > summary').click();
  assert.equal(await page.locator('.kt32-home a[href="/"]').count(),0,'The daily dashboard must not link back to legacy');
  assert(await page.locator('.kt32-home').innerText().then(t=>t.includes('Negocio Simple')));
  assert.equal(await page.locator('.kt32-more,.kt32-home [data-page="staff"]').count(),0);
  const noOverflow=await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1);
  assert(noOverflow,'Simple home must fit a mobile viewport');
  await page.locator('.kt32-home [data-op="run-new"]').click();
  await page.locator('#quick-order-products .product').first().waitFor({state:'visible'});
  assert.equal(await page.locator('#quick-order-products .product').count(),2);
  const preserved=await page.locator('#quick-order-products').elementHandle();
  const search=await page.locator('#product-search').elementHandle();
  await page.locator('.product[data-id="cafe"] [data-op="quick-add"]').click();
  await page.locator('.product[data-id="cafe"] [data-op="quick-add"]').click();
  assert.match(await page.locator('.quick-order-bar > span').innerText(),/^\s*2\s*$/);
  assert.equal(await preserved.evaluate(el=>el===document.getElementById('quick-order-products')),true,'Products must not be rerendered on quick add');
  assert.equal(await search.evaluate(el=>el===document.getElementById('product-search')),true,'Search input must preserve identity/focus');
  await page.locator('.quick-order-bar').click();
  await page.locator('#quick-order-cart').waitFor({state:'visible'});
  await page.locator('[data-op="cart-qty"][data-index="0"][data-delta="1"]').click();
  assert.match(await page.locator('.quick-cart-qty span').first().innerText(),/3/);
  assert.equal(await preserved.evaluate(el=>el===document.getElementById('quick-order-products')),true,'Quantity update must not rerender catalog');
  await page.locator('#quick-order-cart [data-op="cart-close"]').click();
  await page.locator('[data-op="run-back"]').click();
  await page.locator('.kt32-home').waitFor({state:'visible'});
  await page.setViewportSize({width:1280,height:780});
  assert.equal(await page.locator('.kt32-action').first().isVisible(),true);
  // Regression: ordinary KiosTap URL must NOT show V31/classic again.
  await page.goto(BASE+'/',{waitUntil:'domcontentloaded'});
  await page.locator('.kt32-home').waitFor({state:'visible',timeout:16000});
  assert(await page.locator('body').evaluate(el=>el.classList.contains('kt-simple-v32')),'Root must load Simple');
  assert.match(await page.locator('.topbar .crumb').innerText(),/Negocio Simple/);
  assert.equal(await page.locator('.kt32-home a[href="/"]').count(),0,'No return-to-legacy link');
  await page.locator('.topbar-actions .kt39-sound-slot #kt-v4-sound-toggle').waitFor({state:'visible'});
  // Follow the shared appearance setting from the operator to FlowPass.
  await page.evaluate(()=>window.KiosTapTheme.set('dark'));
  await page.locator('#kt-business-sidebar [data-page="finance"]').click();
  await page.locator('.kt56-chart-svg text').first().waitFor({state:'attached',timeout:12000});
  for(const width of [1280,390]){
   await page.setViewportSize({width,height:800});
   const colors=await page.evaluate(()=>{
    const css=selector=>getComputedStyle(document.querySelector(selector));
    return [css('#app .topbar').backgroundColor,css('.kt56-method-label strong').color,
     css('.kt56-chart-svg text').fill,css('.kt56-method-track').backgroundColor];
   });
   assert.match(colors[0],/^rgba?\(23, 27, 32/);
   assert.deepEqual(colors.slice(1),['rgb(244, 247, 250)','rgb(208, 220, 228)','rgb(57, 66, 75)']);
  }
  await page.setViewportSize({width:1280,height:800});
  await page.locator('.kt44-settings-side').evaluate(b=>b.click());
  await page.locator('[data-design-menu]').click({timeout:9000});
  const designer=page.locator('#km-designer');
  const frame=page.frameLocator('#km-designer iframe');
  await frame.locator('#km-board .km-cover strong').waitFor({timeout:10000});
  assert.equal(await frame.locator('#km-board .km-cover strong').textContent(),'Negocio Simple');
  assert.equal(await frame.locator('#km-high b').first().textContent(),'Café de la casa');
  assert.equal(await frame.locator('#km-rewards b').textContent(),'0 de 8 sellos');
  await frame.locator('#km-floats #kt-v4-sound-toggle').waitFor({timeout:6000});
  for(const mode of ['light','dark']){
   await page.evaluate(v=>window.KiosTapTheme.set(v),mode);
   const labels=await designer.locator('button:not([data-key])').evaluateAll(els=>els.map(el=>{const s=getComputedStyle(el);return [s.color,s.webkitTextFillColor,s.backgroundColor]}));
   for(const [color,fill,bg] of labels){assert.equal(fill,color);assert.notEqual(color,bg)}
  }
  await designer.locator('[data-clean]').click();
  assert.equal(await designer.locator('[data-grid]:visible').count(),0);
  await designer.locator('[data-clean]').click();
  const box=await designer.locator('.kd-board').boundingBox();
  const grip=await designer.locator('[data-key=cover] [data-corner=se]').boundingBox();
  await page.mouse.move(grip.x+grip.width/2,grip.y+grip.height/2);
  await page.mouse.down();
  await page.mouse.move(grip.x+grip.width/2-box.width/2,grip.y+grip.height/2,{steps:5});
  await page.mouse.up();
  assert.equal(await designer.locator('output').textContent(),'2 × 2');
  await designer.locator('[data-axis=w]').fill('1');
  await designer.locator('[data-axis=w]').blur();
  assert.equal(await designer.locator('output').textContent(),'1 × 2');
  await frame.locator('#km-board .km-cover[data-width="1"]').waitFor({timeout:5000});
  await designer.locator('[data-layer=floating]').click();
  await page.setViewportSize({width:390,height:844});
  assert(await designer.evaluate(d=>d.scrollWidth<=d.clientWidth+1));
  const saved=page.waitForRequest(r=>r.url().endsWith('/menu-widgets'),{timeout:9000});
  await designer.locator('[data-save-menu]').click();
  const data=(await saved).postDataJSON();
  assert.equal(data.layout.cover.w,1);
  assert.equal(data.floating.sound.x,7);
  await designer.waitFor({state:'detached',timeout:5000});
  await page.goto(BASE+'/flowpass_panel.html?business=simple-tenant',{waitUntil:'domcontentloaded'});
  const theme=page.locator('#fp43-preferences .fp39-theme-setting');
  await theme.waitFor({state:'attached',timeout:12000});
  assert.equal(await page.locator('html').getAttribute('data-kt-theme'),'dark');
  for(const value of ['light','dark','light']){
   const option=theme.locator('[data-theme="'+value+'"]');
   await option.evaluate(button=>button.click());
   assert.equal(await option.getAttribute('aria-pressed'),'true');
   assert.equal(await page.locator('html').getAttribute('data-kt-theme'),value);
  }
  await page.setViewportSize({width:1280,height:780});
  await page.goto(BASE+'/classic',{waitUntil:'domcontentloaded'});
  await page.locator('.module-card').first().waitFor({state:'visible',timeout:16000});
  assert(!(await page.locator('body').evaluate(el=>el.classList.contains('kt-simple-v32'))),'Explicit classic fallback only');

  console.log(type.name()+': SIMPLE_WORKSPACE_V32_MOBILE_DESKTOP_OK');
 }finally{await browser.close();}
}
(async()=>{for(const type of [chromium,webkit])await run(type)})().catch(e=>{console.error(e);process.exitCode=1});
