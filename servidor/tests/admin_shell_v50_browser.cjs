/* Browser regression for integrated business administration.
 * Uses only mock API data: no real companies, payments or licenses are modified.
 */
'use strict';
const {chromium,webkit}=require('playwright');
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const web=path.join(__dirname,'..','web');
const base='http://127.0.0.1:8766';
const overview={
 total_businesses:1,active_monthly_reference_mxn:350,
 businesses:[{id:'b1',name:'Negocio de prueba',slug:'negocio-prueba',status:'active',
  plan_name:'FlowPass Negocio',plan_id:'flowpass_negocio',paid_until:'2026-12-31',
  pending_codes:0,team:{active_accounts:1},employee_limit:3}],
 activity:[],counts:{active:1,expiring:0,expired:0,unlicensed:0,revoked:0,suspended:0},
 team_totals:{active_accounts:1}
};
const plans={flowpass_negocio:{name:'FlowPass Negocio',price_mxn:350,included_employees:3,
 extra_price_mxn:50,kiosk_staff_limit:null,available:true,orders:false,
 features:['Agenda y reservas'],subscribers:1,pending_codes:0,revision:1}};
async function verify(engine,viewport){
 const browser=await engine.launch({headless:true});
 try{
  const page=await browser.newPage({viewport});
  const logs=[];page.on('pageerror',error=>logs.push(error.message));
  await page.addInitScript(()=>{
   sessionStorage.setItem('kt-platform-token','admin-browser-test');
   document.cookie='kt_csrf=local-test; path=/';
  });
  await page.route('**/*',async route=>{
   const u=new URL(route.request().url()),pathname=u.pathname;
   if(pathname==='/platform/control'||pathname==='/platform/licenses'||pathname==='/platform/plans'||pathname==='/platform'){
    const filename=pathname==='/platform'?'platform.html':pathname.endsWith('licenses')?'commercial_console.html':
     pathname.endsWith('plans')?'platform_plans.html':'business_control.html';
    return route.fulfill({status:200,contentType:'text/html',
      body:fs.readFileSync(path.join(web,filename),'utf8')});
   }
   if(pathname.startsWith('/api/')){
    let result={};
    if(pathname==='/api/me')result={user:{is_platform_admin:true}};
    else if(pathname==='/api/platform/businesses')result={businesses:[]};
    else if(pathname==='/api/platform/control/summary')result={business_count:1,
      received_month_cents:0,received_total_cents:0,month:'2026-11',payment_count:0};
    else if(pathname==='/api/platform/console/overview')result=overview;
    else if(pathname==='/api/platform/control/alerts')result={alerts:[]};
    else if(pathname==='/api/platform/plans')result={plans};
    else if(pathname==='/api/platform/plans/history')result={history:[]};
    else if(pathname==='/api/platform/console/activity')result={events:[]};
    else if(pathname==='/api/platform/control/payments')result={payments:[]};
    else if(pathname==='/api/platform/console/businesses/b1')result={
      business:overview.businesses[0],owner:{display_name:'Propietario de prueba'},codes:[],audit:[],team:{people:[]}};
    return route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(result)});
   }
   return route.continue();
  });
  await page.goto(base+'/platform/control#home',{waitUntil:'domcontentloaded'});
  await page.locator('#shell').waitFor({state:'visible',timeout:12000});
  await page.locator('#kt-control-toggle').click();
  await page.locator('#nav [data-page="licenses"]').click();
  await page.locator('#kt50-admin-frame').waitFor({state:'visible'});
  const licenses=page.frameLocator('#kt50-admin-frame');
  await licenses.locator('#app').waitFor({state:'visible',timeout:12000});
  assert.match(page.url(),/\/platform\/control#licenses$/);
  assert.equal(await licenses.locator('.sidebar').isVisible(),false);
  await licenses.locator('#num-businesses').filter({hasText:/^1$/}).waitFor({state:'visible'});
  await licenses.locator('#new-business').evaluate(async el=>{
    await document.fonts.ready;
    await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve())));
    if(typeof el.onclick!=='function')throw Error('Registro sin inicializar');
  });
  // Wait for the parent drawer to finish closing before computing frame coordinates.
  await page.locator('#kt-control-sidebar').evaluate(async el=>{
    await Promise.allSettled(el.getAnimations().filter(a=>a.effect.getTiming().iterations===1).map(a=>a.finished));
  });
  const registration=licenses.locator('#new-business');
  await registration.scrollIntoViewIfNeeded();
  await registration.evaluate(el=>el.scrollIntoView({block:'center',behavior:'instant'}));
  await registration.click();
  await licenses.locator('#register-modal').waitFor({state:'visible',timeout:12000}).catch(async error=>{
    console.error(engine.name(),viewport,logs,await registration.evaluate(el=>({focused:document.activeElement===el,top:el.getBoundingClientRect().top})));
    throw error;
  });
  await page.locator('#kt-control-toggle').click();
  await page.locator('#nav [data-page="plans"]').click();
  const planning=page.frameLocator('#kt50-admin-frame');
  await planning.locator('#form').waitFor({state:'visible',timeout:12000});
  assert.match(page.url(),/\/platform\/control#plans$/);
  assert.equal(await planning.locator('.kt47-plan-sidebar').isVisible(),false);
  assert.equal(await planning.locator('#price').inputValue(),'350');
  const frameSize=await page.locator('#kt50-admin-frame').evaluate(el=>el.getBoundingClientRect().height);
  assert(frameSize>460&&frameSize<12000,'iframe height should adjust without growing forever');
  await page.locator('#kt-control-toggle').click();
  const labels=await page.locator('#nav [data-page="licenses"]>span:last-child').evaluate(el=>({
    width:el.getBoundingClientRect().width,text:el.innerText,
    wordBreak:getComputedStyle(el).wordBreak
  }));
  assert(labels.width>45,'Sidebar label should not be constrained to icon width');
  assert.equal(labels.text,'Licencias');
  await page.locator('#nav [data-page="home"]').click();
  await page.locator('#home-alert-count').waitFor({state:'attached'});
  await page.locator('#kt50-admin-frame').waitFor({state:'detached'});
  assert.equal(await page.locator('#kt50-admin-frame').count(),0);
  // Smoke-test all remaining destinations in the shared app.
  for(const [section,locator] of [
   ['companies','#company-results'],['finances','#payment-form'],
   ['team','#team-results'],['alerts','.columns'],['activity','#audit-results']
  ]){
   await page.locator('#kt-control-toggle').click();
   await page.locator('#nav [data-page="'+section+'"]').click();
   await page.locator(locator).first().waitFor({state:'visible',timeout:12000});
   assert.match(page.url(),new RegExp('#'+section+'$'));
   assert.equal(await page.locator('#kt50-admin-frame').count(),0);
  }
  // Preserve uncommon, older administration tools without leaving the shared shell.
  await page.locator('#kt-control-toggle').click();
  await page.locator('.kt50-side-advanced').click();
  const advanced=page.frameLocator('#kt50-admin-frame');
  await advanced.locator('#result .card').first().waitFor({state:'visible',timeout:12000});
  assert.match(page.url(),/#advanced$/);
  await page.goto(base+'/platform/licenses',{waitUntil:'domcontentloaded'});
  await page.waitForURL('**/platform/control#licenses',{timeout:12000});
  const redirected=page.frameLocator('#kt50-admin-frame');
  await redirected.locator('#company-list').waitFor({state:'visible',timeout:12000});
  assert.equal(logs.length,0,'Browser errors: '+logs.join('; '));
  console.log('ADMIN_SHELL_V50_BROWSER_'+engine.name()+'_'+viewport.width+'_OK');
 }finally{await browser.close()}
}
(async()=>{
 for(const engine of [chromium,webkit]){
  await verify(engine,{width:1280,height:800});
  await verify(engine,{width:390,height:844});
 }
})().catch(error=>{console.error(error);process.exitCode=1});
