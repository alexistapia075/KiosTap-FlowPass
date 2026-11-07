const { chromium, webkit } = require('../../servidor/browser_tests/node_modules/playwright');
const assert = require('node:assert/strict');
const root = process.env.CLINICAS_URL || 'http://127.0.0.1:8790';
async function check(engine) {
  const browser = await engine.launch({headless:true});
  try {
    const page = await browser.newPage({viewport:{width:390,height:844}});
    const errors=[];
    page.on('pageerror', e=>errors.push(e.message));
    await page.goto(root, {waitUntil:'domcontentloaded'});
    await page.locator('#login-form [name=username]').fill('admin-test');
    await page.locator('#login-form [name=password]').fill('TestPasswordLong123');
    await page.locator('#login-form button').click();
    await page.locator('#application:not(.hidden)').waitFor();
    const name=engine.name().replace(/[^a-z]/g,'');
    await page.locator('[data-tab=config]').click();
    await page.locator('#staff-form [name=name]').fill('Profesional de prueba');
    await page.locator('#staff-form [name=username]').fill('doc-'+name);
    await page.locator('#staff-form [name=password]').fill('FictionalPassword123');
    await page.locator('#staff-form button').click();
    await page.locator('#staff-list').getByText('Profesional de prueba').waitFor();
    await page.locator('#service-form [name=name]').fill('Servicio '+name);
    await page.locator('#service-form [name=price]').fill('350.00');
    await page.locator('#service-form button').click();
    await page.locator('#services-list').getByText('Servicio '+name).waitFor();
    await page.locator('[data-tab=agenda]').click();
    await page.locator('#booking-service').selectOption({label:'Servicio '+name+' · $350.00'});
    await page.locator('#booking-professional').selectOption({label:'Profesional de prueba'});
    await page.locator('#booking-form [name=client_alias]').fill('Cliente TEST '+name);
    await page.locator('#booking-form [name=start_time]').fill(name==='chromium'?'10:00':'12:00');
    await page.locator('#booking-form button').click();
    await page.locator('#agenda-list').getByText('Cliente TEST '+name).waitFor();
    await page.locator('[data-tab=recepcion]').click();
    await page.locator('#reception-list [data-action=checked_in]').last().click();
    await page.locator('#reception-list [data-action=completed]').last().waitFor();
    await page.locator('#reception-list [data-action=completed]').last().click();
    await page.locator('[data-tab=caja]').click();
    await page.locator('#cash-list [data-action=charge-cash]').last().waitFor();
    await page.locator('#cash-list [data-action=charge-cash]').last().click();
    await page.locator('#cash-list').getByText('Pago registrado').last().waitFor();
    assert.deepEqual(errors, []);
    // Refreshing the income summary is asynchronous after the paid badge.
    await page.locator('#report-revenue').filter({hasText:/350/}).waitFor({state:'visible',timeout:10000});
    console.log(engine.name()+': independent clinic booking and checkout OK');
  } finally { await browser.close(); }
}
(async()=>{for (const browser of [chromium,webkit]) await check(browser);})()
 .catch(e=>{console.error(e);process.exitCode=1;});