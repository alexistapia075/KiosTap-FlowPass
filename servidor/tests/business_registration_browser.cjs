/* Pruebas de la consola comercial: nunca crean negocios reales. */
const {chromium,webkit}=require('playwright');
const assert=require('node:assert/strict');
const base='http://127.0.0.1:8765/commercial_console.html';

async function check(engine,viewport){
  const browser=await engine.launch({headless:true});
  try {
    const page=await browser.newPage({viewport});
    await page.addInitScript(()=>{
      sessionStorage.setItem('kt-platform-token','cookie-session');
      document.cookie='kt_csrf=test-simulation; path=/';
    });
    let posts=0;let responseStatus=422;
    await page.route('**/api/**',async route=>{
      const url=new URL(route.request().url());
      const path=url.pathname;
      const json=(status,body)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(body)});
      if(path==='/api/platform/plans')return json(200,{plans:{}});
      if(path==='/api/platform/console/overview')return json(200,{
        total_businesses:0,active_monthly_reference_mxn:0,businesses:[],activity:[],
        counts:{active:0,expiring:0,expired:0,revoked:0,suspended:0,unlicensed:0}
      });
      if(path==='/api/platform/businesses'&&route.request().method()==='POST'){
        posts++;
        if(responseStatus===422)return json(422,{detail:[{loc:['body','slug'],type:'string_pattern_mismatch'}]});
        return json(409,{detail:'Identificador en uso'});
      }
      return json(200,{});
    });
    await page.goto(base,{waitUntil:'domcontentloaded'});
    await page.locator('#new-business').waitFor({state:'visible',timeout:12000});
    await page.locator('#new-business').click();
    await page.locator('#register-form [name=business_name]').fill('Empresa de prueba');
    await page.locator('#register-form [name=slug]').fill('empresa-de-prueba');
    await page.locator('#register-form [name=name]').fill('Persona Demo');
    await page.locator('#register-form [name=email]').fill('demo@example.invalid');
    await page.locator('#register-form [name=password]').fill('PasswordPrueba123!');
    await page.locator('#register-form button[type=submit]').click();
    await page.locator('#register-error:not(.hidden)').waitFor({state:'visible',timeout:9000});
    assert.match(await page.locator('#register-error').innerText(),/Identificador web/);
    assert.ok(await page.locator('#register-modal').isVisible());
    assert.equal(await page.locator('#register-form [name=email]').inputValue(),'demo@example.invalid');
    assert.equal(posts,1,'Una sola solicitud por envío');
    responseStatus=409;
    await page.locator('#register-form button[type=submit]').click();
    await page.waitForFunction(()=>document.querySelector('#register-error')?.textContent?.includes('Identificador en uso'));
    assert.equal(posts,2);
    assert.ok(await page.locator('#register-form button[type=submit]').isEnabled());
    console.log(engine.name(),viewport.width,'OK');
  } finally {await browser.close()}
}
(async()=>{
  for(const engine of [chromium,webkit]){
    await check(engine,{width:1280,height:800});
    await check(engine,{width:390,height:844});
  }
})().catch(err=>{console.error(err);process.exitCode=1});
