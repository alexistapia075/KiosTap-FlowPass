/* KiosTap V51 — browser smoke test for customer ordering on desktop/iPhone.
 * Mock public API only. Never creates a real order or consumes a real license.
 */
'use strict';
const {chromium,webkit}=require('playwright');
const fs=require('node:fs'),path=require('node:path');
const assert=require('node:assert/strict');
const web=path.join(__dirname,'..','web');
const base='http://127.0.0.1:8771';
const menu={
 business:{name:'La Providencia',color:'#f1e5d3',hero_image:'',logo:''},
 products:[
  {id:'p1',name:'Tacos de res',category:'Comida',description:'Con salsa fresca',price_cents:9500,available:true,photo:'',
   extras:[{id:'x1',name:'Queso',price_cents:2000}]},
  {id:'p2',name:'Agua mineral',category:'Bebidas',description:'Fría',price_cents:3500,available:true,photo:'',extras:[]},
  {id:'p3',name:'Producto agotado',category:'Comida',description:'Sin stock',price_cents:8000,available:false,photo:'',extras:[]}
 ]
};
async function exercise(engine,viewport){
 const browser=await engine.launch({headless:true});
 try{
  const page=await browser.newPage({viewport});
  const errors=[];let sent=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',async route=>{
   const url=new URL(route.request().url()),p=url.pathname;
   const respond=(status,obj)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(obj)});
   if(p==='/pedido/la-providencia'){
    return route.fulfill({status:200,contentType:'text/html',body:fs.readFileSync(path.join(web,'pedido.html'),'utf8')});
   }
   if(p==='/api/health')return respond(200,{mode:'production'});
   if(p==='/api/public/la-providencia')return respond(200,menu);
   if(p==='/api/public/la-providencia/tables/t1')return respond(200,{name:'Mesa 3'});
   if(p==='/api/public/la-providencia/orders'&&route.request().method()==='POST'){
    sent.push(JSON.parse(route.request().postData()||'{}'));
    return respond(200,{order:{id:'testorder1',folio:12,status:'pending',total_cents:28500},tracking_token:'mocktoken'});
   }
   if(p==='/api/public/la-providencia/track/testorder1')return respond(200,{
    status:'pending',folio:12,total_cents:28500,remaining_cents:28500
   });
   return route.continue();
  });
  await page.goto(base+'/pedido/la-providencia?table=t1',{waitUntil:'domcontentloaded'});
  await page.locator('#menu .kt-guest-product').first().waitFor({state:'visible',timeout:12000});
  const hero=await page.locator('.kt-guest-hero h1').textContent();
  assert.equal(hero?.trim(),'La Providencia');
  assert((await page.locator('.kt-guest-hero').textContent()).includes('Mesa 3'));
  assert.equal(await page.locator('.kt-guest-product').count(),2,'Unavailable item must not render');
  assert((await page.locator('.kt51-order-steps').textContent()).includes('Paga en caja'));
  await page.locator('#kt49-menu-search').fill('agua');
  assert.equal(await page.locator('.kt-guest-product:visible').count(),1,'Live search should filter');
  await page.locator('#kt49-menu-search').fill('');
  await page.locator('[data-action="menu-category"][data-category="Comida"]').click();
  assert.equal(await page.locator('.kt-guest-product:visible').count(),1,'Category filtering');
  await page.locator('[data-action="menu-category"][data-category=""]').click();
  await page.locator('.kt-guest-product .product-bar').first().click();
  await page.locator('[data-action="more"]').click();
  await page.locator('[data-action="add"]').click();
  assert((await page.locator('.kt51-top-cart').textContent()).includes('2'),'Header count must update');
  await page.locator('.kt51-top-cart').click();
  if(viewport.width<=800)assert(await page.locator('#cart-card').evaluate(el=>el.classList.contains('is-open')),'Mobile cart should open');
  await page.locator('[data-action="cart-plus"]').click();
  assert.equal((await page.locator('.kt51-cart-line-heading strong').first().textContent())?.trim(),'$285.00');
  await page.locator('#customer').fill('Cliente de prueba');
  if(viewport.width<=800){
   const style=await page.locator('.kt51-top-actions .kt-v4-audio').evaluate(el=>({
    position:getComputedStyle(el).position,
    width:el.getBoundingClientRect().width,
    overflow:document.documentElement.scrollWidth>window.innerWidth+4
   }));
   assert.equal(style.position,'relative','Sound control should be inline, not floating');
   assert(style.width<=46,'Sound control must be compact');
   assert(!style.overflow,'No horizontal overflow on iPhone');
  }
  await page.locator('#confirm').click();
  await page.locator('.kt-order-steps').waitFor({state:'visible',timeout:12000});
  assert.equal(sent.length,1,'Only one order should be sent');
  assert.equal(sent[0].expected_total_cents,28500);
  assert.equal(sent[0].table_id,'t1');
  assert(sent[0].client_key,'Idempotency key must exist');
  assert((await page.locator('.kt-order-step.current').count())===1,'Order stage must be visible');
  assert.equal(errors.length,0,'Browser errors: '+errors.join('; '));
  console.log('CUSTOMER_V51_'+engine.name()+'_'+viewport.width+'_OK');
 }finally{await browser.close()}
}
(async()=>{
 for(const engine of [chromium,webkit]){
  await exercise(engine,{width:1280,height:800});
  await exercise(engine,{width:390,height:844});
 }
})().catch(e=>{console.error(e);process.exitCode=1});
