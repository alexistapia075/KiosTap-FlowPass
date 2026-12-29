const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');
async function run(engine){
  const browser=await engine.launch({headless:true});
  try{
    const context=await browser.newContext({viewport:{width:390,height:780},serviceWorkers:'block'});
    await context.addCookies([{name:'kt_csrf',value:'test-cookie-only',url:'http://127.0.0.1:8765'}]);
    const page=await context.newPage();
    await page.addInitScript(()=>sessionStorage.setItem('mesa-v093-token','cookie-session'));
    let posts=0;
    let failNextProductPost=false;
    await page.route('**/api/**',async route=>{
      const p=new URL(route.request().url()).pathname;
      const method=route.request().method();
      const reply=(body,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(body)});
      if(p==='/api/health')return reply({mode:'pilot'});
      if(p==='/api/me')return reply({user:{id:'test-owner',display_name:'Dueño',is_platform_admin:false},businesses:[{id:'test-biz',name:'Negocio demo',slug:'negocio-demo',color:'#177b62',role:'owner'}]});
      if(p==='/api/businesses/test-biz/modules')return reply({orders:{enabled:true,subscription:'trial'},flowpass:{enabled:false},plan:{kiosk_employee_limit:5,kiosk_active_employees:1},navigation:['dashboard','orders','catalog','cashier','kitchen','history','products','staff','settings','audit']});
      if(p==='/api/businesses/test-biz/products'&&method==='POST'){
        if(failNextProductPost){failNextProductPost=false;return reply({detail:'Fallo temporal simulado'},503);}
        posts++;return reply({id:'test-product'},201);
      }
      if(p==='/api/businesses/test-biz/products')return reply({products:[]});
      if(p==='/api/businesses/test-biz/orders')return reply({orders:[]});
      if(p==='/api/businesses/test-biz/tables')return reply({tables:[]});
      if(p==='/api/businesses/test-biz/shift')return reply({shift:null});
      if(p.includes('/connections'))return reply({connections:0});
      return reply({});
    });
    await page.goto('http://127.0.0.1:8765/premium_online.html',{waitUntil:'domcontentloaded'});
    await page.locator('#app .mobile-toggle').waitFor({state:'visible',timeout:12000});
    await page.locator('#app .mobile-toggle').click();
    assert.equal(await page.locator('#kt-business-sidebar').evaluate(el=>el.classList.contains('open')),true);
    await page.locator('#kt-business-sidebar').evaluate(el=>{el.scrollTop=140;window.__drawer=el;});
    const initialScroll=await page.locator('#kt-business-sidebar').evaluate(el=>el.scrollTop);
    await page.waitForTimeout(7700); // crosses the 6.5s background refresh
    const drawer=await page.evaluate(()=>({same:document.querySelector('#kt-business-sidebar')===window.__drawer,scroll:document.querySelector('#kt-business-sidebar')?.scrollTop,open:document.querySelector('#kt-business-sidebar')?.classList.contains('open')}));
    assert.ok(drawer.same,'Periodic refresh replaced the sidebar');
    assert.ok(drawer.open,'Periodic refresh closed the sidebar');
    assert.equal(drawer.scroll,initialScroll,'Periodic refresh reset drawer scroll');
    // Select products from the mobile sidebar.
    await page.locator('#app .nav-item[data-page="products"]').click();
    await page.locator('[data-op="new-product"]').click();
    const form=page.locator('#cloud-form');
    await form.locator('[name="name"]').fill('Producto a recuperar');
    await form.locator('[name="category"]').fill('Bebidas');
    await form.locator('[name="description"]').fill('Texto no guardado aún');
    await form.locator('[name="price"]').fill('65.50');
    await form.locator('[name="extras"]').fill('Crema | 12');
    assert.equal(await form.locator('[name="name"]').inputValue(),'Producto a recuperar');
    await page.reload({waitUntil:'domcontentloaded'});
    await page.locator('#app .mobile-toggle').waitFor({state:'visible',timeout:12000});
    await page.locator('#app .mobile-toggle').click();
    await page.locator('#app .nav-item[data-page="products"]').click();
    await page.locator('[data-op="new-product"]').click();
    const recovered=page.locator('#cloud-form');
    assert.equal(await recovered.locator('[name="name"]').inputValue(),'Producto a recuperar');
    assert.equal(await recovered.locator('[name="description"]').inputValue(),'Texto no guardado aún');
    assert.equal(await recovered.locator('[name="price"]').inputValue(),'65.50');
    // A network/server error must not close the editor or delete the unsaved draft.
    failNextProductPost=true;
    await recovered.locator('button[type="submit"]').click();
    assert.equal(await recovered.isVisible(),true,'Failed save closed the editor');
    assert.equal(await page.evaluate(()=>Object.keys(localStorage).filter(k=>k.startsWith('kt-product-draft-v1-')).length),1,'Failed save erased the draft');
    await recovered.locator('button[type="submit"]').click();
    await page.waitForFunction(()=>!document.querySelector('#cloud-form'),{timeout:10000});
    assert.equal(posts,1,'Product should be sent only once');
    assert.equal(await page.evaluate(()=>Object.keys(localStorage).filter(k=>k.startsWith('kt-product-draft-v1-')).length),0,'Draft should clear only after successful save');
    // On desktop, a forced background redraw must preserve the independent sidebar scroll.
    await page.setViewportSize({width:1280,height:420});
    await page.waitForFunction(()=>{
      const el=document.getElementById('kt-business-sidebar');
      return innerWidth===1280 && el && el.clientHeight>0 && el.scrollHeight>el.clientHeight &&
        ['scroll','auto'].includes(getComputedStyle(el).overflowY);
    });
    await page.locator('#kt-business-sidebar').evaluate(el=>{el.scrollTop=160;window.__desktopDrawer=el;window.__desktopScroll=el.scrollTop;});
    const desktopScroll=await page.evaluate(()=>window.__desktopScroll);
    assert.ok(desktopScroll>0,'Desktop sidebar was not scrollable at narrow viewport height');
    await page.evaluate(()=>window.dispatchEvent(new Event('visibilitychange')));
    await page.waitForFunction(()=>document.querySelector('#kt-business-sidebar')!==window.__desktopDrawer,{timeout:10000});
    assert.equal(await page.locator('#kt-business-sidebar').evaluate(el=>el.scrollTop),desktopScroll,'Desktop redraw reset sidebar scroll');
    console.log(engine.name(),'mobile menu stable, product draft recovered, failed save retained, desktop scroll preserved');
  }finally{await browser.close();}
}
(async()=>{await require('./wait_for_operator.cjs')();for(const engine of [chromium,webkit])await run(engine);})().catch(e=>{console.error(e);process.exitCode=1});
