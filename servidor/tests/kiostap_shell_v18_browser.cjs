/* KiosTap 3 shell — behavior/accessibility smoke tests, Chromium and WebKit.
 * Backend is mocked; never sends a real payment, order or tenant mutation. */
const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');
const BASE='http://127.0.0.1:8765/premium_online.html';

async function run(browserType){
 const browser=await browserType.launch({headless:true});
 try{
  const context=await browser.newContext({viewport:{width:1280,height:800},serviceWorkers:'block'});
  await context.addCookies([{name:'kt_csrf',value:'test-cookie-only',url:'http://127.0.0.1:8765'}]);
  const page=await context.newPage();
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.addInitScript(()=>sessionStorage.setItem('mesa-v093-token','dummy-session'));
  await page.route('**/api/**',route=>{
   const pathname=new URL(route.request().url()).pathname;
   const reply=d=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(d)});
   if(pathname==='/api/health')return reply({mode:'pilot'});
   if(pathname==='/api/me')return reply({user:{id:'shell-owner',display_name:'Persona demo'},businesses:[{id:'shell-biz',name:'Restaurante Prueba',slug:'restaurante-prueba',color:'#147b6c',role:'owner',logo:'/uploads/shell-biz/logo-11111111-1111-4111-8111-111111111112.webp',hero_image:'/uploads/shell-biz/hero-11111111-1111-4111-8111-111111111111.webp'}]});
   if(pathname==='/api/businesses/shell-biz/modules')return reply({orders:{enabled:true,subscription:'trial'},flowpass:{enabled:false},navigation:['services','dashboard','orders','catalog','cashier','kitchen','history','products','staff','settings','audit'],plan:{}});
   if(pathname==='/api/businesses/shell-biz/products')return reply({products:[{id:'a',name:'Café',category:'Bebidas',description:'',price_cents:4000,available:true,extras:[]}]});
   if(pathname==='/api/businesses/shell-biz/orders')return reply({orders:[]});
   if(pathname==='/api/businesses/shell-biz/tables')return reply({tables:[]});
   if(pathname==='/api/businesses/shell-biz/shift')return reply({shift:null});
   return reply({});
  });
  // The module hero and glass service cards belong to the classic workspace.
  const classic=new URL('/classic',BASE).href;
  await page.route(classic,route=>route.fulfill({path:require('node:path').join(__dirname,'../web/premium_online.html'),contentType:'text/html'}));
  await page.goto(classic,{waitUntil:'domcontentloaded'});
  const toggle=page.locator('.mobile-toggle'),sidebar=page.locator('#kt-business-sidebar');
  await toggle.waitFor({state:'visible',timeout:12000});
  assert.equal(await sidebar.getAttribute('aria-hidden'),'true','Drawer closed initially');
  assert.equal(await page.locator('.module-hero .kt-hero-photo').count(),1,'Business-specific hero appears on services');
  assert.equal(await page.locator('.module-hero .kt-hero-logo').count(),1,'Business logo appears on services');
  assert.equal(await sidebar.evaluate(el=>el.inert),true,'Closed drawer not keyboard focusable');
  assert.equal(await page.locator('link[href*="kiostap_integrated_shell_v18.css"]').count(),1,'Design integration loaded');
  const topbar=await page.locator('.topbar').evaluate(el=>{
   const s=getComputedStyle(el);return {radius:parseFloat(s.borderTopLeftRadius),backdrop:s.backdropFilter||s.webkitBackdropFilter}
  });
  assert(topbar.radius>=18,'Top bar is round');
  assert.match(topbar.backdrop,/blur/,'Top bar blurs background');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),true,'No desktop horizontal overflow');

  // Same three-line button opens and closes on desktop.
  await toggle.click();
  await sidebar.waitFor({state:'visible'});
  assert.equal(await toggle.getAttribute('aria-expanded'),'true');
  assert.equal(await sidebar.getAttribute('aria-hidden'),'false');
  assert.equal(await sidebar.evaluate(el=>el.inert),false);
  await sidebar.locator('.kt-drawer-close').click();
  await sidebar.waitFor({state:'hidden'});
  assert.equal(await toggle.getAttribute('aria-expanded'),'false','X closes drawer');
  assert.equal(await toggle.evaluate(el=>el===document.activeElement),true,'Focus returns to menu trigger');

  await toggle.click();
  await page.keyboard.press('Escape');
  await sidebar.waitFor({state:'hidden'});
  assert.equal(await toggle.getAttribute('aria-expanded'),'false','Escape closes drawer');

  await toggle.click();
  await page.locator('#app .backdrop').click({position:{x:600,y:300}});
  await sidebar.waitFor({state:'hidden'});
  assert.equal(await toggle.getAttribute('aria-expanded'),'false','Outside click closes drawer');

  await toggle.click();
  await sidebar.locator('[data-page="orders"]').click();
  await page.locator('#quick-order-products .product').first().waitFor({state:'visible'});
  assert.equal(await sidebar.getAttribute('aria-hidden'),'true','Navigation closes drawer');
  assert.equal(await page.locator('.product[data-id="a"]').count(),1,'Real product display remains');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),true,'Orders desktop no overflow');
  await toggle.click();
  await sidebar.locator('[data-page="settings"]').click();
  await page.locator('#hero-upload-form').waitFor({state:'visible'});
  assert.equal(await page.locator('#logo-upload-form input[type="file"]').count(),1,'Owner can upload logo');
  assert.equal(await page.locator('.kt-settings-hero-preview').count(),1,'Saved hero is previewed');
  await toggle.click();
  await sidebar.locator('[data-page="dashboard"]').click();
  assert.equal(await page.locator('.kt-dashboard-hero .kt-hero-photo').count(),1,'Business hero appears in dashboard');
  assert.equal(await page.locator('.kt-dashboard-hero .kt-hero-logo').count(),1,'Business logo appears in dashboard');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),true,'Branding layout no desktop overflow');

  await page.setViewportSize({width:390,height:844});
  await page.waitForTimeout(150);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),true,'No mobile horizontal overflow');
  await toggle.click();
  await sidebar.waitFor({state:'visible'});
  const radius=await sidebar.evaluate(el=>parseFloat(getComputedStyle(el).borderTopLeftRadius));
  assert(radius>=25,'Mobile menu round and floating');
  await sidebar.locator('.kt-drawer-close').click();
  await sidebar.waitFor({state:'hidden'});
  assert.deepEqual(errors,[],'No client-side exceptions');
  console.log(browserType.name()+': floating shell desktop/mobile, X, Esc, veil, navigation OK');
  await context.close();
 }finally{await browser.close()}
}
(async()=>{for(const b of [chromium,webkit])await run(b)})().catch(e=>{console.error(e);process.exitCode=1});
