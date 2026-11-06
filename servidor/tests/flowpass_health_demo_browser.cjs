const { chromium, webkit } = require('playwright');
const assert = require('node:assert/strict');

async function test(browserType) {
  const browser = await browserType.launch({headless: true});
  try {
    const context = await browser.newContext({
      viewport: {width: 390, height: 844},
      serviceWorkers: 'block'
    });
    const page = await context.newPage();
    const outboundApi = [];
    page.on('request', req => {
      if (new URL(req.url()).pathname.startsWith('/api/')) outboundApi.push(req.url());
    });

    await page.goto('http://127.0.0.1:8765/flowpass_health_demo.html', {waitUntil:'domcontentloaded'});
    assert.match(await page.title(), /FlowPass Health/);
    assert.equal(await page.locator('#count-reception').innerText(), '2');
    assert.equal(await page.locator('#stat-waiting').innerText(), '1');
    assert.equal(await page.locator('#stat-ready').innerText(), '1');
    assert.match(await page.locator('.insight-warning').innerText(), /solo en la memoria/);
    assert.equal(await page.locator('input[name="patient_name"]').count(), 0, 'No identity entry fields');

    // Synthetic reception: no real patient identity or actual business tickets.
    await page.locator('[data-op="new-arrival"]').click();
    assert.equal(await page.locator('#count-reception').innerText(), '3');
    assert.match(await page.locator('#selected-summary').innerText(), /A-003/);

    // Nursing owns triage. A single pressure reading must be rejected.
    await page.locator('button.nav-item[data-tab="nursing"]').click();
    await page.locator('[data-patient="syn-003"] [data-op="start-triage"]').click();
    assert.equal(await page.locator('#stat-triage').innerText(), '1');
    await page.locator('#vitals-form [name="temperature_c"]').fill('37.2');
    await page.locator('#vitals-form [name="systolic_mmhg"]').fill('118');
    await page.locator('#vitals-form button[type="submit"]').click();
    assert.match(await page.locator('#notice').innerText(), /ambos valores de presión arterial/);
    assert.equal(await page.locator('#stat-triage').innerText(), '1');

    await page.locator('#vitals-form [name="diastolic_mmhg"]').fill('76');
    await page.locator('#vitals-form [name="oxygen_saturation_pct"]').fill('98');
    await page.locator('#vitals-form button[type="submit"]').click();
    assert.equal(await page.locator('#stat-triage').innerText(), '0');
    assert.equal(await page.locator('#stat-ready').innerText(), '2');

    // Doctor sees the vitals, reviews them, then receives UNSIGNED note.
    await page.locator('button.nav-item[data-tab="doctor"]').click();
    await page.locator('[data-patient="syn-003"] [data-op="start-consult"]').click();
    assert.equal(await page.locator('#stat-consulting').innerText(), '1');
    assert.match(await page.locator('#workspace-view').innerText(), /37.2/);
    assert.match(await page.locator('#workspace-view').innerText(), /118/);
    assert.equal(await page.locator('[data-op="prepare-note"]').count(), 0, 'Review required before note');
    await page.locator('[data-op="review-vitals"]').click();
    await page.locator('[data-op="prepare-note"]').click();
    assert.match(await page.locator('#workspace-view').innerText(), /BORRADOR SIN FIRMA/);
    assert.match(await page.locator('#workspace-view').innerText(), /Receta digital · No disponible/);
    assert.equal(await page.locator('button:has-text("Firmar")').count(), 0);
    await page.locator('#medical-note-form [name="assessment"]').fill('Texto ficticio de prueba');
    await page.locator('#medical-note-form button[type="submit"]').click();
    assert.equal(await page.locator('#medical-note-form [name="assessment"]').inputValue(), 'Texto ficticio de prueba');

    // Refresh forgets data; no server calls or browser storage.
    await page.reload({waitUntil:'domcontentloaded'});
    assert.equal(await page.locator('#count-reception').innerText(), '2');
    assert.equal(await page.locator('#stat-consulting').innerText(), '0');
    assert.equal(await page.evaluate(() => localStorage.length), 0);
    assert.equal(outboundApi.length, 0, 'No API calls from the simulation');
    await page.setViewportSize({width: 1280, height: 800});
    assert.equal(await page.locator('.navigation').isVisible(), true);
    assert.equal(await page.locator('#workspace-view').isVisible(), true);
    console.log(browserType.name() + ': patient flow, vitals, unsigned note, reset and privacy gates OK');
  } finally {
    await browser.close();
  }
}

(async () => {
  for (const browser of [chromium, webkit]) await test(browser);
})().catch(err => {
  console.error(err);
  process.exitCode = 1;
});
