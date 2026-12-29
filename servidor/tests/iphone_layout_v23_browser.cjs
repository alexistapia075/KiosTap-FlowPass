/* Chromium/WebKit V23 iPhone regressions, mocked tenant/API: NO live writes. */
const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');
const BASE='http://127.0.0.1:8765';
const view={width:390,height:844};
async function noOverflow(page,label){
 const rect=await page.evaluate(()=>({outer:document.documentElement.scrollWidth,body:document.body.scrollWidth,inner:innerWidth}));
 assert(rect.outer<=rect.inner+3,label+': horizontal overflow '+JSON.stringify(rect));
}
async function run(engine){
 const browser=await engine.launch({headless:true});
 try{
  const ctx=await browser.newContext({viewport:view,serviceWorkers:'block'});
  await ctx.addCookies([{name:'kt_csrf',value:'test-only',url:BASE}]);
  const page=await ctx.newPage();
  const errs=[];page.on('pageerror',e=>errs.push(e.message));
  await page.addInitScript(()=>sessionStorage.setItem('mesa-v093-token','fake-no-production'));
  await page.route('**/api/**',async route=>{
   const p=new URL(route.request().url()).pathname;
   const json=obj=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(obj)});
   if(p==='/api/health')return json({mode:'pilot'});
   if(p==='/api/me')return json({user:{id:'test-owner',display_name:'Owner',is_platform_admin:false},businesses:[{id:'biz-mobile',name:'La Providencia',slug:'la-providencia',color:'#dcf6e2',role:'owner'}]});
   if(p==='/api/businesses/biz-mobile/modules')return json({orders:{enabled:true,subscription:'trial'},flowpass:{enabled:true,subscription:'trial'},navigation:['services','dashboard','orders','catalog','cashier','products','staff','settings'],plan:{kiosk_employee_limit:5}});
   if(p==='/api/businesses/biz-mobile/products')return json({products:[{id:'product-1',name:'Café',category:'Bebidas',description:'Caliente',price_cents:5000,available:true,extras:[]}]});
   if(p==='/api/businesses/biz-mobile/shift')return json({shift:{id:'shift-1',opening_cents:10000,expected_cents:15000}});
   if(p==='/api/businesses/biz-mobile/orders')return json({orders:[]});
   if(p==='/api/businesses/biz-mobile/tables')return json({tables:[]});
   if(p==='/api/businesses/biz-mobile/plan')return json({plan:'negocio',flowpass_tier:'negocio'});
   if(p==='/api/flowpass/businesses/biz-mobile/license')return json({active:true,status:'active'});
   if(p==='/api/flowpass/public-base')return json({base_url:BASE});
   if(p==='/api/flowpass/businesses/biz-mobile')return json({counts:{waiting:0,called:0,serving:0},settings:{enabled:true,business_type:'restaurant',service_minutes:15,stations:1,services:['Atención']},active:[],recent:[]});
   return json({});
  });
  await page.goto(BASE+'/premium_online.html',{waitUntil:'domcontentloaded'});
  await page.locator('#app .mobile-toggle').waitFor({state:'visible',timeout:12000});
  await page.waitForFunction(()=>document.querySelector('#app .topbar-actions .kt-v23-toolbar-sound')!==null);
  await noOverflow(page,'KiosTap dashboard');
  assert.equal(await page.locator('.topbar [data-op="logout"]').isVisible(),false);
  await page.locator('.mobile-toggle').click();
  assert.equal(await page.locator('#kt-business-sidebar .kt-v23-mobile-logout').isVisible(),true);
  await page.locator('#kt-business-sidebar [data-page="products"]').click();
  await page.locator('.kt-v23-product-card').first().waitFor({state:'visible'});
  assert.equal(await page.locator('.kt-v23-catalog-table').isVisible(),false);
  assert.equal(await page.locator('.kt-v23-product-card [data-op="availability"]').count(),1);
  await noOverflow(page,'Catalog');
  assert(await page.locator('.kt-v23-product-card [data-op="availability"]').evaluate(el=>el.getBoundingClientRect().right<=innerWidth+2),'Product availability switch clipped');
  await page.locator('.mobile-toggle').click();
  await page.locator('#kt-business-sidebar [data-page="cashier"]').click();
  await page.locator('.cash-shift-banner').waitFor({state:'visible'});
  assert(await page.locator('.cash-shift-banner [data-op="close-shift"]').evaluate(el=>el.getBoundingClientRect().right<=innerWidth+2),'Close till button clipped');
  await noOverflow(page,'Cashier');
  await page.locator('.mobile-toggle').click();
  await page.locator('#kt-business-sidebar [data-page="orders"]').click();
  await page.locator('.quick-order-bar').waitFor({state:'visible'});
  assert.equal(await page.locator('#app .topbar-actions .kt-v23-toolbar-sound').count(),1);
  const overlap=await page.evaluate(()=>{
   const a=document.querySelector('.kt-v23-toolbar-sound').getBoundingClientRect();
   const b=document.querySelector('.quick-order-bar').getBoundingClientRect();
   return a.left<b.right&&a.right>b.left&&a.top<b.bottom&&a.bottom>b.top;
  });
  assert(!overlap,'Sound toggle overlaps mobile order cart');
  await noOverflow(page,'Quick order');
  await page.goto(BASE+'/planes.html',{waitUntil:'domcontentloaded'});
  await page.waitForFunction(()=>!!document.querySelector('.header .kt-v23-toolbar-sound'));
  await noOverflow(page,'Plans');
  const hColor=await page.locator('.hero h1').evaluate(el=>getComputedStyle(el).color);
  assert(['rgb(21, 62, 50)','rgb(24, 59, 45)'].includes(hColor),'Unreadable plan heading: '+hColor);
  await page.goto(BASE+'/flowpass_panel.html',{waitUntil:'domcontentloaded'});
  await page.locator('[data-fp40-nav="more"]:visible').first().click();
  await page.locator('[data-fp43-more-action="settings"]:visible').first().click();
  await page.locator('.fp34-sound-slot #kt-v4-sound-toggle').waitFor({state:'visible'});
  const position=await page.locator('.fp22-topbar').evaluate(el=>getComputedStyle(el).position);
  assert(['relative','sticky','static'].includes(position),'Header must occupy layout space: '+position);
  await page.locator('#fp-site-link[href="/planes?business=biz-mobile"]:not(.hidden)').waitFor({state:'attached',timeout:8000});

  assert.equal(await page.locator('.fp-fin-tabs #fp23-plan-link').count(),0,'Plans link must not be inside tab strip');
  await noOverflow(page,'FlowPass tabs');
  await page.setViewportSize({width:320,height:780});
  await noOverflow(page,'FlowPass 320px');
  await page.setViewportSize({width:1280,height:840});
  await page.locator('#fp21-sidebar #fp-site-link').waitFor({state:'visible'});
  assert.deepEqual(errs,[],'Unhandled JS errors: '+errs.join('; '));
  console.log(engine.name(),': V23 KiosTap/FlowPass iPhone visual layout checks passed');
  await ctx.close();
 } finally { await browser.close(); }
}
(async()=>{for(const engine of [chromium,webkit])await run(engine)})().catch(e=>{console.error(e);process.exitCode=1});
