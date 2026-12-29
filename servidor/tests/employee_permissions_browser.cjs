/* Pruebas de interfaz con datos simulados; no llaman a KiosTap en producción. */
const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');
const BASE='http://127.0.0.1:8765/premium_online.html';

async function run(engine,viewport){
 const browser=await engine.launch({headless:true});
 try{
  const context=await browser.newContext({viewport,serviceWorkers:'block'});
  await context.addCookies([{name:'kt_csrf',value:'test-only-cookie',url:'http://127.0.0.1:8765'}]);
  const page=await context.newPage();
  await page.addInitScript(()=>{
   sessionStorage.setItem('mesa-v093-token','cookie-session');
  });
  let created=null,modified=null,employeeMode=false;
  await page.route('**/api/**',async route=>{
    const path=new URL(route.request().url()).pathname;
    const method=route.request().method();
    const json=(body,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(body)});
    if(path.endsWith('/role-layout'))return json({cashier:{modules:['catalog','cashier','history'],dock:[]},kitchen:{modules:['kitchen'],dock:[]}});
    if(path.endsWith('/overview'))return json({sales:[{date:'2026-12-28',net:5000},{date:'2026-12-29',net:10000}],notes:[],expenses:[0,0]});
    if(path==='/api/health')return json({mode:'pilot'});
    if(path==='/api/me')return json({user:{id:employeeMode?'test-worker':'test-owner',display_name:employeeMode?'Empleado':'Dueño',is_platform_admin:false},businesses:[{id:'test-biz',name:'Negocio de prueba',slug:'negocio-de-prueba',color:'#177b62',role:employeeMode?'kitchen':'owner'}]});
    if(path==='/api/businesses/test-biz/modules')return json({
      orders:{enabled:true,subscription:'trial'},flowpass:{enabled:false},
      plan:{kiosk_employee_limit:6,kiosk_active_employees:1},
      navigation:employeeMode?['dashboard','catalog']:['overview','dashboard','orders','catalog','cashier','kitchen','history','products','staff','settings','audit']
    });
    if(path==='/api/businesses/test-biz/products')return json({products:[]});
    if(path==='/api/businesses/test-biz/orders')return json({orders:[]});
    if(path==='/api/businesses/test-biz/tables')return json({tables:[]});
    if(path==='/api/businesses/test-biz/shift')return json({shift:null});
    if(path==='/api/businesses/test-biz/staff'&&method==='GET')return json({staff:[
      {id:'test-owner',display_name:'Dueño',email:'owner@example.invalid',role:'owner',active:1,archived:0,kiosk_seat_enabled:1,modules:[]},
      {id:'test-worker',display_name:'Empleado de prueba',email:'worker@example.invalid',role:'kitchen',active:1,archived:0,kiosk_seat_enabled:1,modules:['kitchen']}
    ]});
    if(path==='/api/businesses/test-biz/staff'&&method==='POST'){
      created=route.request().postDataJSON();
      return json({id:'new-staff'},201);
    }
    if(path==='/api/businesses/test-biz/staff/test-worker/modules'&&method==='PUT'){
      modified=route.request().postDataJSON();
      return json({ok:true,modules:modified.modules});
    }
    if(path.startsWith('/api/businesses/test-biz/connections'))return json({connections:0});
    return json({},200);
  });
  await page.goto(BASE,{waitUntil:'domcontentloaded'});
  await page.locator('.kh-sales').waitFor({state:'visible'});
  assert.equal(await page.locator('.kh-bars button').count(),2);
  await page.locator('.kh-primary').click();
  await page.locator('.mobile-bottom [data-op="operator-more"]').click();
  const sheet=page.locator('.kt62-more-sheet');
  assert.equal(await sheet.locator('[data-page="finance"]').count(),0);
  await sheet.locator('[data-op="logout"]').scrollIntoViewIfNeeded();
  await sheet.locator('[aria-label="Cerrar Más"]').click({trial:true});
  assert(await sheet.locator('.kt62-more-item strong').evaluateAll(labels=>labels.length>0&&labels.every(el=>{
    const style=getComputedStyle(el);
    return el.innerText.trim()&&style.opacity==='1'&&style.webkitTextFillColor!==getComputedStyle(el.closest('.kt62-more-item')).backgroundColor;
  })));
  await sheet.locator('[data-page="staff"]').click();
  await page.locator('[data-op="staff-add"]').waitFor({state:'visible'});
  await page.locator('[data-op="staff-add"]').click();
  const modal=page.locator('.cloud-modal');
  await modal.locator('.kt-staff-module-item').first().waitFor({state:'visible'});
  assert.equal(await modal.locator('input[name="modules"]').count(),12);
  assert.equal(await modal.locator('input[name="modules"][value="messages"]').isChecked(),false);
  assert.equal(await modal.locator('input[name="modules"][value="cashier"]').isChecked(),true);
  await modal.locator('[name="role"]').selectOption('kitchen');
  assert.equal(await modal.locator('input[name="modules"][value="kitchen"]').isChecked(),true);
  assert.equal(await modal.locator('input[name="modules"][value="cashier"]').isChecked(),false);
  await modal.locator('input[name="modules"][value="dashboard"]').check();
  await modal.locator('[name="name"]').fill('Nuevo empleado');
  await modal.locator('[name="email"]').fill('new@example.invalid');
  await modal.locator('[name="password"]').fill('ClaveTemporal1234!');
  await modal.locator('form').locator('button[type="submit"]').click();
  await page.waitForFunction(()=>!document.querySelector('.cloud-modal'),{timeout:10000});
  assert.equal(created?.role,'kitchen');
  assert.deepEqual(new Set(created?.modules),new Set(['dashboard','kitchen']));
  await page.locator('[data-op="staff-permissions"][data-id="test-worker"]').click();
  await page.locator('.cloud-modal input[name="modules"][value="catalog"]').check();
  await page.locator('.cloud-modal input[name="modules"][value="messages"]').check();
  await page.locator('.cloud-modal form button[type="submit"]').click();
  await page.waitForFunction(()=>!document.querySelector('.cloud-modal'),{timeout:10000});
  assert.deepEqual(new Set(modified?.modules),new Set(['kitchen','catalog','messages']));
  employeeMode=true;
  await page.reload({waitUntil:'domcontentloaded'});
  await page.locator('.mobile-bottom [data-page="catalog"]').waitFor({state:'visible'});
  await page.locator('.mobile-bottom [data-op="operator-more"]').click();
  for(const id of ['staff','cashier','kitchen','messages']){
    assert.equal(await page.locator('#app [data-page="'+id+'"],.kt62-more-sheet [data-page="'+id+'"]').count(),0);
  }
  assert.equal(await sheet.locator('[data-page="catalog"]').count(),0);
  assert(await sheet.locator('[data-page="dashboard"]').isVisible());
  console.log(engine.name(),viewport.width,'PASS');
 } finally{await browser.close()}
}
(async()=>{await require('./wait_for_operator.cjs')();for(const engine of [chromium,webkit])await run(engine,{width:390,height:844})})()
 .catch(err=>{console.error(err);process.exitCode=1});
