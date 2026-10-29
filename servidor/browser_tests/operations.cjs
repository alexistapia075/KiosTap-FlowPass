const {chromium}=require('playwright');const assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH||undefined,headless:true,args:['--no-sandbox','--disable-dev-shm-usage']});
 try{
 const base=process.env.TEST_BASE||'http://127.0.0.1:8766',bid=process.env.TEST_BUSINESS,table=process.env.TEST_TABLE;
 const context=await browser.newContext({viewport:{width:1280,height:900}});const page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
 assert.equal((await context.request.post(base+'/api/login',{data:{email:'browser-ops@test.invalid',password:'BrowserTestPassword123!'},headers:{'X-KiosTap-Cookie-Auth':'1'}})).status(),200);
 await page.goto(base+'/mesas?business='+bid);await page.getByRole('heading',{name:'Mesa prueba',exact:true}).waitFor();
 await page.locator('#new-table').click();await page.locator('[name=name]').fill('Terraza navegador');await page.locator('[name=seats]').fill('6');await page.locator('#editor button[type=submit]').click();await page.getByRole('heading',{name:'Terraza navegador'}).waitFor();
 await page.locator('[data-action=qr]').first().click();await page.waitForFunction(()=>document.querySelector('img.qr')?.naturalWidth>0);await page.emulateMedia({media:'print'});assert(await page.locator('dialog').isVisible());assert.equal(await page.locator('main').isVisible(),false);await page.screenshot({path:require('node:path').join(require('node:os').tmpdir(),'kiostap-qr-print.png'),fullPage:true});await page.emulateMedia({media:'screen'});await page.locator('[data-action=close]').click();
 await page.setViewportSize({width:390,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await page.screenshot({path:require('node:path').join(require('node:os').tmpdir(),'kiostap-tables-mobile.png'),fullPage:true});await page.setViewportSize({width:1280,height:900});
 await page.locator('[data-action=edit]').first().click();await page.locator('[name=qty]').fill('5');await page.locator('[name=reason]').fill('Añadir una bebida');await page.locator('#editor button[type=submit]').click();await page.waitForFunction(()=>!document.querySelector('dialog').open);
 await page.locator('[data-action=split]').click();await page.locator('[data-group="0"]').fill('2');await page.locator('[data-group="1"]').fill('3');await page.locator('#editor button[type=submit]').click();await page.waitForFunction(()=>!document.querySelector('dialog').open);
 let data=await (await context.request.get(base+'/api/businesses/'+bid+'/orders')).json();assert.equal(data.orders.filter(o=>o.parent_order_id).length,2);assert.equal(data.orders.filter(o=>o.parent_order_id).reduce((n,o)=>n+o.total_cents,0),6170);
 await page.screenshot({path:require('node:path').join(require('node:os').tmpdir(),'kiostap-tables-desktop.png'),fullPage:true});
 await page.goto(base+'/');await page.locator('[data-op=nav][data-page=cashier]').first().click();await page.locator('[data-op=open-shift]').click();await page.locator('[name=opening]').fill('0');await page.locator('#cloud-form button[type=submit]').click();await page.waitForFunction(()=>!document.querySelector('#cloud-form'));
 await page.locator('[data-op=paid]').first().click();await page.waitForFunction(()=>document.querySelectorAll('[data-op=paid]').length===1);await page.locator('[data-op=paid]').click();await page.waitForFunction(()=>document.querySelectorAll('[data-op=paid]').length===0);
 data=await (await context.request.get(base+'/api/businesses/'+bid+'/shift')).json();assert.equal(data.shift.expected_cents,6170);
 data=await (await context.request.get(base+'/api/businesses/'+bid+'/inventory')).json();assert.equal(data.ingredients[0].stock_milli,5000);
 await page.locator('[data-op=nav][data-page=orders]').first().click();await page.locator('[data-op=expand]').first().click();await page.locator('[data-op=cart-add]').click();await page.locator('#order-table').selectOption(table);await page.locator('#order-customer').fill('Pedido de mesa desde caja');await page.locator('[data-op=checkout]').click();await page.waitForFunction(()=>!document.querySelector('.cloud-pending'));
 data=await (await context.request.get(base+'/api/businesses/'+bid+'/orders')).json();assert(data.orders.some(o=>o.customer==='Pedido de mesa desde caja'&&o.table_id===table));
 // Offline is a local draft, then server-validated sync on the same app.
 await page.locator('[data-op=offline-prepare]').first().click();await page.waitForURL('**/sin-conexion');await page.getByRole('heading',{name:'Tu carrito'}).waitFor();
 await context.setOffline(true);await page.reload();await page.getByRole('heading',{name:'Tu carrito'}).waitFor();
 await page.getByRole('button',{name:'Añadir Café de prueba',exact:true}).click();await page.locator('#customer').fill('Borrador offline');await page.locator('#customer').blur();
 await page.reload();assert.match(await page.locator('#cart').innerText(),/Café de prueba/);assert.equal(await page.locator('#customer').inputValue(),'Borrador offline');
 await page.goto(base+'/cloud');await page.getByRole('heading',{name:'Borrador sin conexión'}).waitFor();assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert.equal(await page.evaluate(async()=>{try{await fetch('/api/me');return true}catch{return false}}),false);
 await page.setViewportSize({width:390,height:844});assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));await page.screenshot({path:require('node:path').join(require('node:os').tmpdir(),'kiostap-offline-mobile.png'),fullPage:true});await page.setViewportSize({width:1280,height:900});
 await context.setOffline(false);
 const currentProduct=(await (await context.request.get(base+'/api/businesses/'+bid+'/products')).json()).products[0];
 const csrf=await page.evaluate(()=>decodeURIComponent(document.cookie.split(';').map(x=>x.trim()).find(x=>x.startsWith('kt_csrf='))?.slice(8)||''));
 assert.equal((await context.request.put(base+'/api/businesses/'+bid+'/products/'+currentProduct.id,{headers:{'X-CSRF-Token':csrf},data:{...currentProduct,price_cents:1300}})).status(),200);
 await page.locator('#return').click();await page.locator('[data-op=nav][data-page=orders]').first().click();
 assert.equal(await page.locator('#order-customer').inputValue(),'Borrador offline');await page.locator('[data-op=checkout]').click();await page.getByText('Pedido rechazado por el servidor.',{exact:false}).waitFor();
 data=await (await context.request.get(base+'/api/businesses/'+bid+'/orders')).json();assert.equal(data.orders.filter(o=>o.customer==='Borrador offline').length,0);
 await page.locator('[data-op=cart-reprice]').click();await page.getByText('Precios actualizados.',{exact:false}).waitFor();await page.locator('[data-op=checkout]').click();await page.waitForFunction(()=>!document.querySelector('.cloud-pending'));
 data=await (await context.request.get(base+'/api/businesses/'+bid+'/orders')).json();assert.equal(data.orders.filter(o=>o.customer==='Borrador offline').length,1);
 await page.locator('[data-op=expand]').first().click();await page.locator('[data-op=cart-add]').click();
 const beforeQuota=data.orders.length;
 await page.evaluate(()=>{window.savedSetItem=Storage.prototype.setItem;Storage.prototype.setItem=function(key,value){if(key.startsWith('mesa-lista-v093-draft-'))throw new DOMException('Quota exceeded','QuotaExceededError');return window.savedSetItem.call(this,key,value)}});
 await page.locator('[data-op=checkout]').click();await page.getByText('No se pudo guardar la clave del envío.',{exact:false}).waitFor();
 data=await (await context.request.get(base+'/api/businesses/'+bid+'/orders')).json();assert.equal(data.orders.length,beforeQuota);
 await page.evaluate(()=>{Storage.prototype.setItem=window.savedSetItem;delete window.savedSetItem});
 await page.locator('[data-op=logout]').click();await context.setOffline(true);await page.goto(base+'/sin-conexion');assert.equal(await page.locator('#workspace').isVisible(),false);await context.setOffline(false);
 // Real public QR journey on a separate browser session.
 const customer=await browser.newContext({viewport:{width:390,height:844}});const guest=await customer.newPage();guest.on('pageerror',e=>errors.push(e.message));await guest.goto(base+'/pedido/browser-ops?table='+table);await guest.locator('[data-action=open]').first().click();await guest.locator('[data-action=add]').click();
 assert.equal((await context.request.post(base+'/api/login',{data:{email:'browser-ops@test.invalid',password:'BrowserTestPassword123!'},headers:{'X-KiosTap-Cookie-Auth':'1'}})).status(),200);
 const newCsrf=(await context.cookies()).find(c=>c.name==='kt_csrf').value;
 assert.equal((await context.request.put(base+'/api/businesses/'+bid+'/products/'+currentProduct.id,{headers:{'X-CSRF-Token':newCsrf},data:{...currentProduct,price_cents:1400}})).status(),200);
 await guest.locator('[data-action=checkout]').click();await guest.getByText('El servidor rechazó el pedido.',{exact:false}).waitFor();assert.equal(await guest.locator('#status-box').count(),0);
 await guest.locator('[data-action=reprice]').click();await guest.getByText('Precios actualizados.',{exact:false}).waitFor();await guest.locator('[data-action=checkout]').click();await guest.locator('#status-box').waitFor();assert.match(await guest.locator('#status-box').innerText(),/Esperando pago/);assert(await guest.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 await guest.screenshot({path:require('node:path').join(require('node:os').tmpdir(),'kiostap-qr-mobile.png'),fullPage:true});
 // FlowPass: commit on server, deliberately drop only response, reload then recover.
 const booking=await customer.newPage();booking.on('pageerror',e=>errors.push(e.message));await booking.goto(base+'/flowpass-reservar/browser-ops');await booking.locator('[data-service]').first().click();await booking.locator('#next').click();await booking.locator('[data-pro]').first().click();await booking.locator('#next').click();await booking.locator('[data-day]').nth(3).click();await booking.locator('[data-time]').first().click();await booking.locator('#next').click();await booking.locator('#customerName').fill('Cliente automatizado');
 let dropped=false;await booking.route('**/booking/reservations',async route=>{if(!dropped&&route.request().method()==='POST'){dropped=true;await route.fetch();await route.abort('failed');}else await route.continue();});
 await booking.locator('#next').click();await booking.getByRole('heading',{name:'Reserva sin confirmar'}).waitFor();await booking.reload();await booking.locator('#retryPending').click();await booking.getByRole('heading',{name:'¡Tu cita está reservada!'}).waitFor();assert(await booking.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
 assert.equal(await booking.locator('#sumService').innerText(),'Corte');assert.equal(await booking.locator('#sumStaff').innerText(),'Profesional prueba');assert.equal(await booking.locator('#progressCount').innerText(),'COMPROBANTE');assert.equal(await booking.locator('#kt-v4-sound-toggle').evaluate(e=>getComputedStyle(e).position),'relative');
 await booking.screenshot({path:require('node:path').join(require('node:os').tmpdir(),'kiostap-booking-mobile.png'),fullPage:true});
 assert.deepEqual(errors,[]);console.log(JSON.stringify({qr_stale_price:true,offline_stale_price:true,storage_quota_block:true,offline_reload:true,offline_sync:true,offline_logout:true,tables:true,table_selector:true,qr_print:true,edit:true,split:true,cash_cents:6170,stock_milli:5000,qr_mobile:true,booking_lost_response_reload:true,mobile_overflow:false,page_errors:errors}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
