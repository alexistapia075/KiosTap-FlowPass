'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium,webkit}=require('playwright');
const html=fs.readFileSync(path.join(__dirname,'..','web','pedido.html'),'utf8');
const photoGood='/uploads/business-demo/11111111-1111-4111-8111-111111111111.webp';
const photoBroken='/uploads/business-demo/22222222-2222-4222-8222-222222222222.webp';
const menu={business:{name:'La Providencia',slug:'la-providencia',color:'#2b7355',payment_mode:'flexible',qr_mode:'pay_first',logo:null,hero_image:null},products:[
{id:'coffee',name:'Café Americano',category:'Café',description:'Caliente o frío',price_cents:4500,available:true,photo:photoGood,extras:[]},
{id:'latte',name:'Latte',category:'Café',description:'Con leche',price_cents:6000,available:true,photo:photoBroken,extras:[{id:'extra-shot',name:'Shot extra',price_cents:1000}]},
{id:'water',name:'Agua mineral',category:'Bebidas',description:'330 ml',price_cents:3000,available:true,photo:null,extras:[]}
]};
async function run(browserType,name){
 const browser=await browserType.launch({headless:true});
 const context=await browser.newContext({viewport:{width:390,height:844},isMobile:name==='webkit',hasTouch:name==='webkit',serviceWorkers:'block'});
 const page=await context.newPage(),sent=[];
 const custom={order:['cover','featured'],layout:{cover:{x:0,y:0,w:1,h:2},featured:{x:1,y:0,w:3,h:2},menu:{x:0,y:2,w:4,h:1}},floating:{cart:{x:1,y:14,w:6,h:2},sound:{x:7,y:0,w:1,h:1},club:{x:0,y:0,w:3,h:1}}};
 let designed=false;
 await page.route('**/pedido/la-providencia*',route=>route.fulfill({status:200,contentType:'text/html',body:html}));
 await page.route('**/api/loyalty/la-providencia',route=>route.fulfill({json:{program:{active:true}}}));
 await page.route('**/api/health',route=>route.fulfill({status:200,contentType:'application/json',body:'{"ok":true}'}));
 await page.route('**/api/public/la-providencia**',async route=>{
  const u=new URL(route.request().url()),p=u.pathname;
  if(p==='/api/public/la-providencia'&&route.request().method()==='GET')return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(designed?{...menu,business:{...menu.business,menu_widgets:JSON.stringify(custom)}}:menu)});
  if(p==='/api/public/la-providencia/tables/t1')return route.fulfill({status:200,contentType:'application/json',body:'{"id":"t1","name":"Mesa 7"}'});
  if(p==='/api/public/la-providencia/orders'&&route.request().method()==='POST'){sent.push(JSON.parse(route.request().postData()));return route.fulfill({status:201,contentType:'application/json',body:JSON.stringify({order:{id:'order-1',folio:41,status:'pending',total_cents:18500,qr_mode:'staff_approval'},tracking_token:'t'.repeat(40)})});}
  if(p==='/api/public/la-providencia/track/order-1')return route.fulfill({status:200,contentType:'application/json',body:'{"folio":41,"status":"pending","total_cents":18500,"remaining_cents":18500,"qr_mode":"staff_approval","kitchen_stage":null}'});
  return route.fulfill({status:404,contentType:'application/json',body:'{"detail":"not found"}'});
 });
 await page.route('**/uploads/business-demo/**',route=>route.request().url().includes('22222222-2222-4222-8222-222222222222')?route.fulfill({status:404}):route.fulfill({status:200,contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="80" height="80"><rect width="80" height="80" fill="#dcebe3"/></svg>'}));
 await page.goto('http://127.0.0.1:8771/pedido/la-providencia?table=t1');
 await page.locator('.km-item[data-id=coffee]').waitFor();
 assert.equal(await page.locator('.km-item').count(),3,'All catalog products should load');
 assert.equal(await page.locator('[data-kt49-menu-section]').count(),2,'Todo should group products by category');
 assert.deepEqual(await page.locator('.kt-v2-category-title').allTextContents(),['Bebidas','Café'],'Category headings should be visible under Todo');
 const indicator=page.locator('.kt49-category-indicator');
 await indicator.waitFor({state:'visible'});
 assert((await indicator.evaluate(el=>parseFloat(getComputedStyle(el).width)))>0,'Category indicator should have a measurable active width');
 await page.locator('[data-action="menu-category"][data-category="Bebidas"]').click();
 assert.equal(await page.locator('[data-kt49-menu-item]:visible').count(),1,'Category filter should show only matching products');
 assert.notEqual(await indicator.evaluate(el=>el.style.transform),'translateX(0px)','Green category indicator should slide to the selected category');
 await page.locator('#kt-guest-fab').click();
 await page.locator('.kt-guest-cart.is-open').waitFor();
 await page.locator('.kt-cart-close').click();
 await page.locator('[data-action="menu-category"][data-category=""]').click();
 assert.equal(await page.locator('[data-kt49-menu-item]:visible').count(),3,'Todo should restore all products after a cart render');
 await page.locator('[data-action="search-toggle"]').click();
 await page.locator('#kt49-menu-search').fill('cafe');
 assert.equal(await page.locator('[data-kt49-menu-item]:visible').count(),2,'Accent-insensitive search should match Café');
 await page.locator('#kt49-menu-search').fill('');
 await page.locator('.km-item img[src="'+photoGood+'"]').waitFor();
 await page.waitForFunction(src=>{const i=document.querySelector('img[src="'+src+'"]');return i&&i.complete&&i.naturalWidth>0},photoGood);
 await page.waitForSelector('.km-item .kt-v2-photo-fallback');
 assert.equal(await page.locator('.km-item .kt-v2-photo-fallback').count(),1,'Broken catalog photo should get a neutral fallback');
 assert.equal(await page.locator('.km-item[data-id="water"] img,.km-item[data-id="water"] .kt-v2-photo-fallback').count(),0,'Photo-less products should not leave empty image spaces');
 assert.equal(await page.locator('.km-item .km-detail[data-action="quick-add"][aria-label^="Elegir"]').count(),3);
 assert.equal(await page.locator('.km-item[data-id="water"] .km-food').textContent(),'🥤');
 assert.equal(await page.locator('.km-item[data-id="latte"] .km-food').textContent(),'☕');
 await page.locator('.km-sticky #kt-v4-sound-toggle').waitFor();
 await page.locator('.km-sticky kt-loyalty a').waitFor();
 await page.emulateMedia({colorScheme:'dark'});
 await page.locator('#km-theme').click();
 assert.equal(await page.locator('html').getAttribute('data-menu-theme'),'light');
 assert.equal(await page.locator('.km-item').first().evaluate(e=>getComputedStyle(e).backgroundColor),'rgb(255, 255, 255)');
 for(const width of [1280,390]){
 await page.setViewportSize({width,height:844});
 for(const cols of [1,2,4,3]){
  await page.locator('#km-options summary').click();
  await page.locator('#km-options [data-cols="'+cols+'"]').click();
  assert.equal(await page.locator('.kt-v2-category-products').first().evaluate(el=>getComputedStyle(el).gridTemplateColumns.split(' ').length),cols);
  const sizes=await page.locator('.km-item').evaluateAll(items=>items.map(item=>[item.offsetWidth,item.offsetHeight,item.querySelector('.product-image').offsetHeight]));
  assert(sizes.every(s=>s[2]>0&&s.every((v,i)=>Math.abs(v-sizes[0][i])<=1)),JSON.stringify({width,cols,sizes}));
  assert(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
 }
 }
 assert.equal(await page.locator('.km-item .product-info .kt49-pick-product').count(),0,'No duplicate Personalizar label in product card');
 assert.equal(await page.locator('.km-item .product-bar[data-action="open"]').count(),0,'Only Elegir button opens customization');
 await page.locator('.km-item .km-detail[data-action="quick-add"][data-id="coffee"]').click();
 await page.locator('#note').waitFor();
 await page.locator('[data-action=close-detail]').click();
 assert.equal(await page.locator('#km-dialog').isVisible(),false);
 await page.locator('.km-item .km-detail[data-action="quick-add"][data-id="coffee"]').click();
 await page.locator('#note').waitFor();
 assert(await page.locator('#km-dialog[open] #note').isVisible());
 await page.locator('#note').fill('Sin hielo');
 await page.locator('[data-action="add"][data-id="coffee"]').click();
 assert(await page.locator('#kt-guest-fab').textContent().then(t=>t.includes('1 producto')));
 await page.locator('#kt-guest-fab').waitFor({state:'visible'});
 await page.locator('#kt-guest-fab').click();
 await page.locator('[data-action="edit-note"][data-index="0"]').click();
 await page.locator('#cart-note').fill('Sin hielo');
 await page.locator('[data-action="save-note"][data-index="0"]').click();
 assert(await page.getByText('Indicaciones: Sin hielo').isVisible(),'Cart note should save and display');
 await page.locator('.kt-cart-close').click();
 await page.locator('.km-item .km-detail[data-action="quick-add"][data-id="latte"]').click();
 await page.locator('#note').waitFor();
 await page.locator('#note').fill('Sin azúcar');
 await page.locator('[data-extra="extra-shot"]').check();
 assert.equal(await page.locator('#note').inputValue(),'Sin azúcar','Note survives selecting extras');
 await page.locator('[data-action="more"]').click();
 assert.equal(await page.locator('#note').inputValue(),'Sin azúcar','Note survives quantity rerender');
 await page.locator('[data-action="add"][data-id="latte"]').click();
 await page.locator('.km-item .km-detail[data-action="quick-add"][data-id="water"]').click();
 await page.locator('#note').waitFor();
 assert(await page.locator('#km-dialog[open] #note').isVisible());
 await page.locator('[data-action=close-detail]').click();
 await page.locator('#kt-guest-fab').click();
 assert(await page.getByText('Indicaciones: Sin azúcar').isVisible(),'Latte note appears in cart');
 await page.locator('input[name="payment-timing"][value="after"]').check();
 await page.locator('#customer').fill('Prueba QR');
 designed=true;
 await page.reload();
 await page.locator('#km-board .km-cover').waitFor();
 assert.equal(await page.locator('#km-board .km-cover').evaluate(el=>el.style.gridColumnEnd),'span 1');
 await page.locator('#km-floats #kt-v4-sound-toggle').waitFor();
 await page.locator('#km-floats kt-loyalty a').waitFor();
 assert.equal(await page.locator('#km-floats #kt-guest-fab').count(),1);
 assert.equal(await page.locator('html').getAttribute('data-menu-theme'),'light');
 await page.locator('#kt-guest-fab').waitFor({state:'visible'});
 assert.equal(await page.locator('#menu').getAttribute('data-cols'),'3');
 await page.locator('#kt-guest-fab').click();
 assert(await page.getByText('Indicaciones: Sin hielo').isVisible(),'Cart and notes persist after reload');
 assert(await page.getByText('Indicaciones: Sin azúcar').isVisible(),'Second note persists after reload');
 await page.locator('#confirm').click();
 await page.locator('h2').filter({hasText:'Tu orden #041'}).waitFor();
 assert.equal(sent.length,1,'Checkout should submit once');
 const payload=sent[0];
 assert.equal(payload.mode,'here');assert.equal(payload.table_id,'t1');assert.equal(payload.payment_timing,'after');assert.equal(payload.customer,'Prueba QR');
 assert.equal(payload.expected_total_cents,18500);
 assert(payload.client_key&&payload.client_key.length>=12);
 assert.equal(payload.lines.length,2);
 const coffee=payload.lines.find(x=>x.product_id==='coffee'),latte=payload.lines.find(x=>x.product_id==='latte');
 assert.equal(coffee.note,'Sin hielo');assert.equal(coffee.quantity,1);
 assert.equal(latte.note,'Sin azúcar');assert.equal(latte.quantity,2);assert.deepEqual(latte.extra_ids,['extra-shot']);
 assert(await page.getByText('Pedido registrado').isVisible());
 await browser.close();
 console.log('CUSTOMER_ORDER_V2_BROWSER_OK_'+name);
}

async function runModeChoice(browserType,name){
 const browser=await browserType.launch({headless:true});
 const context=await browser.newContext({viewport:{width:390,height:844},isMobile:name==='webkit',hasTouch:name==='webkit',serviceWorkers:'block'});
 const page=await context.newPage(),sent=[];
 await page.route('**/pedido/la-providencia*',route=>route.fulfill({status:200,contentType:'text/html',body:html}));
 await page.route('**/api/health',route=>route.fulfill({status:200,contentType:'application/json',body:'{"ok":true}'}));
 await page.route('**/api/public/la-providencia**',async route=>{
  const u=new URL(route.request().url()),p=u.pathname;
  if(p==='/api/public/la-providencia'&&route.request().method()==='GET')return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(menu)});
  if(p==='/api/public/la-providencia/orders'&&route.request().method()==='POST'){sent.push(JSON.parse(route.request().postData()));return route.fulfill({status:201,contentType:'application/json',body:JSON.stringify({order:{id:'takeout-1',folio:42,status:'pending',total_cents:4500,qr_mode:'pay_first'},tracking_token:'u'.repeat(40)})});}
  if(p==='/api/public/la-providencia/track/takeout-1')return route.fulfill({status:200,contentType:'application/json',body:'{"folio":42,"status":"pending","total_cents":4500,"remaining_cents":4500,"qr_mode":"pay_first","kitchen_stage":null}'});
  return route.fulfill({status:404,contentType:'application/json',body:'{"detail":"not found"}'});
 });
 await page.route('**/uploads/business-demo/**',route=>route.fulfill({status:200,contentType:'image/svg+xml',body:'<svg xmlns="http://www.w3.org/2000/svg" width="80" height="80"><rect width="80" height="80" fill="#dcebe3"/></svg>'}));
 await page.goto('http://127.0.0.1:8771/pedido/la-providencia');
 await page.locator('.kt-mode-dialog').waitFor();
 await page.locator('[data-action="mode-select"][data-mode="takeout"]').click();
 await page.locator('.kt-mode-dialog').waitFor({state:'detached'});
 await page.reload();
 await page.locator('.km-item[data-id=coffee]').waitFor();
 assert.equal(await page.locator('.kt-mode-dialog').count(),0,'Selected order mode should persist after reload');
 await page.locator('.km-item .km-detail[data-action="quick-add"][data-id="coffee"]').click();
 await page.locator('[data-action="add"][data-id="coffee"]').click();
 await page.locator('#kt-guest-fab').click();
 await page.locator('#confirm').click();
 await page.locator('h2').filter({hasText:'Tu orden #042'}).waitFor();
 assert.equal(sent.length,1,'Takeaway checkout should submit once');
 assert.equal(sent[0].mode,'takeout','Takeaway choice should be included in the order payload');
 assert.equal(sent[0].table_id,null,'Non-table takeaway order should not invent a table');
 await browser.close();
 console.log('CUSTOMER_MODE_CHOICE_BROWSER_OK_'+name);
}
(async()=>{await run(chromium,'chromium');await run(webkit,'webkit');await runModeChoice(chromium,'chromium');await runModeChoice(webkit,'webkit')})().catch(e=>{console.error(e);process.exit(1)});
