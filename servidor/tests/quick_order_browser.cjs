const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');

async function check(browserType){
 const browser=await browserType.launch({headless:true});
 try{
  const context=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block'});
  await context.addCookies([{name:'kt_csrf',value:'test-cookie-only',url:'http://127.0.0.1:8765'}]);
  const page=await context.newPage();
  const postBodies=[];
  await page.addInitScript(()=>sessionStorage.setItem('mesa-v093-token','test-session'));
  await page.route('**/api/**',async route=>{
   const url=new URL(route.request().url()),path=url.pathname,method=route.request().method();
   const reply=(payload,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(payload)});
   if(path==='/api/health')return reply({mode:'pilot'});
   if(path==='/api/me')return reply({user:{id:'owner-quick',display_name:'Dueña',is_platform_admin:false},businesses:[{id:'biz-quick',name:'Restaurante Prueba',slug:'restaurante-prueba',color:'#177b62',role:'owner'}]});
   if(path==='/api/businesses/biz-quick/modules')return reply({orders:{enabled:true,subscription:'trial'},flowpass:{enabled:false},navigation:['services','dashboard','orders','catalog','cashier','kitchen','history','products','staff','settings','audit'],plan:{}});
   if(path==='/api/businesses/biz-quick/products')return reply({products:[
    {id:'coffee',name:'Café Americano',category:'Bebidas',description:'Caliente',available:true,price_cents:4500,extras:[]},
    {id:'latte',name:'Latte',category:'Bebidas',description:'Con leche',available:true,price_cents:6000,extras:[{id:'syrup',name:'Vainilla',price_cents:1000}]},
    {id:'sandwich',name:'Sándwich',category:'Comidas',description:'Especial',available:true,price_cents:8500,extras:[]}
   ]});
   if(path==='/api/businesses/biz-quick/tables')return reply({tables:[{id:'t1',name:'Mesa 1',active:true}]});
   if(path==='/api/businesses/biz-quick/orders'&&method==='POST'){
    postBodies.push(JSON.parse(route.request().postData()));
    return reply({order:{id:'order-7',folio:7}},201);
   }
   if(path==='/api/businesses/biz-quick/orders')return reply({orders:[]});
   if(path==='/api/businesses/biz-quick/shift')return reply({shift:null});
   return reply({});
  });
  async function enterOrders(){
   await page.locator('#app .mobile-toggle').waitFor({state:'visible',timeout:12000});
   await page.locator('#app .mobile-toggle').click();
   await page.locator('#app .nav-item[data-page="orders"]').click();
   await page.locator('#quick-order-products .product').first().waitFor({state:'visible'});
  }
  await page.goto('http://127.0.0.1:8765/premium_online.html',{waitUntil:'domcontentloaded'});
  await enterOrders();
  assert.equal(await page.locator('#quick-order-products .product').count(),3,'Show every real catalog product');
  const portal=page.locator('#kt-mobile-cart-portal-v25');
  await portal.waitFor({state:'attached'});
  assert.equal(await portal.evaluate(el=>el.parentElement===document.body),true,'Cart must be outside the animated app');
  assert.equal(await page.locator('#quick-order-cart').isVisible(),false,'Cart starts closed');
  const layout=await page.locator('#quick-order-cart').evaluate(el=>({
    position:getComputedStyle(el).position,z:getComputedStyle(el.parentElement).zIndex,
    left:el.getBoundingClientRect().left,right:el.getBoundingClientRect().right
  }));
  assert.equal(layout.position,'fixed');
  assert(layout.left>=0&&layout.right<=390,'iPhone cart is within viewport');
  assert(Number(layout.z)>=80,'Portal is above bottom tabs');

  // Categories and accent-insensitive search must not rebuild the search input.
  await page.locator('[data-op="order-category"][data-category="Bebidas"]').click();
  assert.equal(await page.locator('#quick-order-products .product').count(),2,'Bebidas filter');
  await page.locator('[data-op="order-category"][data-category="Comidas"]').click();
  assert.equal(await page.locator('#quick-order-products .product').count(),1,'Comidas filter');
  await page.locator('[data-op="order-category"][data-category=""]').click();
  await page.locator('#product-search').fill('cafe');
  assert.equal(await page.locator('#quick-order-products .product').count(),1,'Accent-insensitive search');
  assert.equal(await page.locator('#product-search').inputValue(),'cafe','Search preserves typing');
  await page.locator('#product-search').fill('');

  // Add a plain item with one touch and merge successive touches into one line.
  await page.locator('.product[data-id="coffee"] [data-op="quick-add"]').click();
  await page.locator('.product[data-id="coffee"] [data-op="quick-add"]').click();
  assert.match(await page.locator('.quick-order-bar > span').innerText(),/^\s*2\s*$/);
  assert.match(await page.locator('.quick-order-bar').innerText(),/\$90/);
  await page.locator('.quick-order-bar').click();
  assert.equal(await page.locator('.quick-order-cart').evaluate(el=>el.classList.contains('is-open')),true,'Mobile cart opens on first tap');
  await page.locator('#quick-order-cart').waitFor({state:'visible'});
  await page.locator('#quick-order-cart').evaluate(el=>Promise.allSettled(el.getAnimations().filter(a=>a.effect.getTiming().iterations===1).map(a=>a.finished)));
  assert.equal(await page.locator('#quick-order-cart').getAttribute('aria-modal'),'true');
  const geometry=await page.evaluate(()=>{
    const r=document.querySelector('#quick-order-cart').getBoundingClientRect();
    const navigation=document.querySelector('.mobile-bottom').getBoundingClientRect();
    return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,navTop:navigation.height?navigation.top:innerHeight};
  });
  assert(geometry.left>=0&&geometry.right<=390,'Cart stays within horizontal viewport');
  assert(geometry.bottom<=geometry.navTop+4,'Cart does not cover bottom navigation');
  await page.locator('[data-op="cart-qty"][data-index="0"][data-delta="1"]').click();
  assert.match(await page.locator('.quick-cart-qty span').first().innerText(),/3/,'Adjust quantity without removing item');
  await page.locator('#quick-order-cart [data-op="cart-close"]').click();

  // Reopening the application must preserve the unsubmitted ticket.
  await page.reload({waitUntil:'domcontentloaded'}); // reload the same business
  await enterOrders();
  assert.match(await page.locator('.quick-order-bar > span').innerText(),/^\s*3\s*$/,'Local draft survives refresh');
  assert.match(await page.locator('.quick-order-bar').innerText(),/\$135/,'Draft total survives refresh');

  // Customize a different product with a chosen extra and free-text note.
  await page.locator('.product[data-id="latte"] [data-op="expand"]').first().click();
  await page.locator('.product[data-id="latte"] [data-extra="syrup"]').check();
  await page.locator('#cloud-note').fill('Sin azúcar');
  await page.locator('.product[data-id="latte"] [data-op="qty-up"]').click();
  await page.locator('.product[data-id="latte"] [data-op="cart-add"]').click();
  assert.match(await page.locator('.quick-order-bar > span').innerText(),/^\s*5\s*$/);
  assert.match(await page.locator('.quick-order-bar').innerText(),/\$275/);

  // Check the same cart and order metadata are submitted to existing secure endpoints.
  await page.locator('.quick-order-bar').click();
  await page.locator('#order-table').selectOption('t1');
  await page.locator('#order-customer').fill('Laura');
  await page.locator('#quick-order-cart [data-op="checkout"]').click();
  await page.waitForFunction(()=>/^\s*0\s*$/.test(document.querySelector('.quick-order-bar > span')?.textContent||''));
  assert.equal(postBodies.length,1,'Must submit precisely one order');
  assert.equal(postBodies[0].table_id,'t1');
  assert.equal(postBodies[0].customer,'Laura');
  assert.equal(postBodies[0].expected_total_cents,27500);
  assert.deepEqual(postBodies[0].lines.map(x=>({id:x.product_id,quantity:x.quantity,extras:x.extra_ids,note:x.note})),[
   {id:'coffee',quantity:3,extras:[],note:''},
   {id:'latte',quantity:2,extras:['syrup'],note:'Sin azúcar'}
  ]);
  assert.equal(await page.locator('#quick-order-cart [data-op="checkout"]').isDisabled(),true);

  await page.setViewportSize({width:1280,height:760});
  await page.waitForFunction(()=>!document.getElementById('kt-mobile-cart-portal-v25'));

  assert.equal(await page.locator('.quick-order-bar').isVisible(),false,'Desktop shows cart beside catalog, no floating bar');
  assert.equal(await page.locator('#quick-order-cart').isVisible(),true,'Desktop cart visible');
  console.log(browserType.name()+': categorías, búsqueda, alta rápida, carrito, extras, persistencia y envío correctos');
 }finally{await browser.close();}
}
(async()=>{for(const b of [chromium,webkit])await check(b)})().catch(e=>{console.error(e);process.exitCode=1});
