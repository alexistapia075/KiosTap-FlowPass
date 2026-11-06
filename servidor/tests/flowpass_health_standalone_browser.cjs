/**
 * Offline, zero-network preview smoke test. The production-safe demo lives
 * in one HTML file and must not fetch APIs, sync patient data or persist PHI.
 */
const { chromium, webkit } = require('playwright');
const assert = require('node:assert/strict');
const { pathToFileURL } = require('node:url');
const path = require('node:path');

const html = pathToFileURL(path.resolve(__dirname, '../../FlowPass_Health_Vista_Previa.html')).href;

async function run(engine) {
  const browser = await engine.launch({headless:true});
  try {
    const context = await browser.newContext({viewport:{width:390,height:844}});
    const page = await context.newPage();
    const external = [];
    page.on('request', req => { if (!req.url().startsWith('file://')) external.push(req.url()); });
    await page.goto(html, {waitUntil:'domcontentloaded'});
    await page.locator('#count-reception').filter({hasText:'2'}).waitFor();
    assert.match(await page.title(), /FlowPass Health/);
    assert.match(await page.locator('body').innerText(), /datos ficticios|ficticio/i);
    await page.locator('[data-op="new-arrival"]').click();
    assert.equal(await page.locator('#count-reception').innerText(), '3');
    await page.locator('button.nav-item[data-tab="nursing"]').click();
    await page.locator('[data-patient="syn-003"] [data-op="start-triage"]').click();
    await page.locator('#vitals-form [name="temperature_c"]').fill('36.7');
    await page.locator('#vitals-form [name="weight_kg"]').fill('64.5');
    await page.locator('#vitals-form button[type="submit"]').click();
    assert.equal(await page.locator('#stat-ready').innerText(), '2');
    await page.locator('button.nav-item[data-tab="doctor"]').click();
    await page.locator('[data-patient="syn-003"] [data-op="start-consult"]').click();
    await page.locator('[data-op="review-vitals"]').click();
    await page.locator('[data-op="prepare-note"]').click();
    assert.match(await page.locator('#workspace-view').innerText(), /BORRADOR SIN FIRMA/);
    assert.equal(await page.evaluate(() => localStorage.length), 0);
    assert.equal(external.length, 0, 'Standalone demo must not use network resources');
    await page.reload({waitUntil:'domcontentloaded'});
    assert.equal(await page.locator('#count-reception').innerText(), '2');
    console.log(engine.name() + ': offline single-file preview passed');
    await context.close();
  } finally { await browser.close(); }
}

(async()=>{for(const engine of [chromium,webkit]) await run(engine);})()
  .catch(e=>{console.error(e);process.exitCode=1;});
