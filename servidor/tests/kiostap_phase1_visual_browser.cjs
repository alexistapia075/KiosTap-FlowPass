/* Phase 1 visual-only smoke checks for Chromium + WebKit.
 * No real sessions, orders, payment routes or patient/clinic data. */
const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');
const BASE='http://127.0.0.1:8765/premium_online.html';

async function check(browserType){
 const browser=await browserType.launch({headless:true});
 try{
  const context=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block'});
  const page=await context.newPage();
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  let signedIn=false;
  await page.route('**/api/**',async route=>{
   const pathname=new URL(route.request().url()).pathname;
   const reply=d=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(d)});
   if(pathname==='/api/health')return reply({mode:'pilot'});
   if(pathname==='/api/me'&&!signedIn)return route.fulfill({status:401,contentType:'application/json',body:'{}'});
   if(pathname==='/api/me')return reply({user:{id:'kt-test',display_name:'Persona de prueba'},businesses:[{id:'test-business',name:'Tienda ficticia',slug:'tienda-test',role:'owner',color:'#177b62'}]});
   if(pathname==='/api/businesses/test-business/modules')return reply({orders:{enabled:true,subscription:'trial'},flowpass:{enabled:false},navigation:['services','dashboard','orders','catalog','cashier','kitchen','history','products','staff','settings','audit'],plan:{}});
   if(pathname==='/api/businesses/test-business/products')return reply({products:[]});
   if(pathname==='/api/businesses/test-business/tables')return reply({tables:[]});
   if(pathname==='/api/businesses/test-business/orders')return reply({orders:[]});
   return reply({});
  });
  // The module hero and glass service cards belong to the classic workspace.
  const classic=new URL('/classic',BASE).href;
  await page.route(classic,route=>route.fulfill({path:require('node:path').join(__dirname,'../web/premium_online.html'),contentType:'text/html'}));
  await page.goto(classic,{waitUntil:'domcontentloaded'});
  await page.locator('.kt38-auth-shell').waitFor();
  assert.equal(await page.locator('link[href*="kiostap_prismatic_phase1.css"]').count(),1);
  const login=await page.locator('.kt38-auth-shell').evaluate(el=>{
    const cs=getComputedStyle(el);
    return {background:cs.backgroundImage,backdrop:cs.backdropFilter||cs.webkitBackdropFilter,color:getComputedStyle(el.querySelector('h1')).color};
  });
  assert.match(login.background,/gradient/i,'Login uses optical material');
  assert.notEqual(login.color,'rgba(0, 0, 0, 0)','Login has readable title');
  assert.equal(await page.locator('input[name="password"]').count(),1,'No login form change');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),true,'Login has no horizontal overflow');

  // Existing app loads the dashboard by default. Navigate to Services
  // through the same authorized menu as real users before reading modules.
  signedIn=true;
  await context.addCookies([{name:'kt_csrf',value:'test-cookie-only',url:'http://127.0.0.1:8765'}]);
  await page.addInitScript(()=>sessionStorage.setItem('mesa-v093-token','synthetic-token'));
  await page.reload({waitUntil:'domcontentloaded'});
  await page.locator('.mobile-toggle').waitFor({state:'visible',timeout:15000});
  await page.locator('.mobile-toggle').click();
  await page.locator('.nav-item[data-page="services"]').click();
  await page.locator('.module-card').first().waitFor({state:'visible',timeout:15000});
  // The existing interface replaces cards during asynchronous refresh.
  // Capture computed style from the same attached DOM element atomically.
  const cardHandle=await page.waitForFunction(()=>{
    const el=document.querySelector('.module-card');
    if(!el?.isConnected)return false;
    const st=getComputedStyle(el);
    if(!st.backgroundImage.includes('gradient'))return false;
    return {background:st.backgroundImage,filter:st.backdropFilter||st.webkitBackdropFilter,
            border:st.borderTopColor,product:document.body.dataset.prismProduct};
  },null,{timeout:12000});
  const card=await cardHandle.jsonValue();
  assert.match(card.background,/gradient/,'Module cards show a transparent glass lens');
  assert.match(card.filter,/blur/,'Glass material has real backdrop filter');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),true,'Modules must fit 390px');
  const menu=page.locator('#kt-business-sidebar');
  await page.locator('.mobile-toggle').click();
  await menu.locator('[data-page="dashboard"]').click();
  await page.locator('.topbar-title').filter({hasText:'Vista general'}).waitFor();
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),true,'Dashboard must fit 390px');
  await page.setViewportSize({width:1280,height:800});
  await page.locator('.topbar').waitFor();
  const topbar=await page.locator('.topbar').evaluate(el=>getComputedStyle(el).backgroundImage);
  assert.match(topbar,/gradient/i,'Desktop top bar uses glass material');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+2),true,'Desktop no horizontal overflow');
  assert.deepEqual(errors,[],'No JavaScript errors from styling');
  console.log(browserType.name()+': login, glass modules, sidebar, dashboard and viewport OK');
  await context.close();
 }finally{await browser.close()}
}
(async()=>{for(const browser of [chromium,webkit])await check(browser);})()
.catch(e=>{console.error(e);process.exitCode=1});
