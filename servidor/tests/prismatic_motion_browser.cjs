const { chromium, webkit } = require('playwright');
const assert = require('node:assert/strict');
(async () => {
 for (const engine of [chromium, webkit]) {
 const browser = await engine.launch({headless:true});
 try {
  const page = await browser.newPage({reducedMotion:'no-preference'});
  await page.goto('http://127.0.0.1:8765/premium_online.html', {waitUntil:'domcontentloaded'});
  const result = await page.evaluate(async()=>{
    const style=document.createElement('link');style.rel='stylesheet';style.href='/prismatic_motion_v1.css';
    document.head.appendChild(style);
    await new Promise((resolve,reject)=>{style.onload=resolve;style.onerror=reject});
    document.body.setAttribute('data-kt-surface','operator');
    const overlay=document.createElement('div');overlay.id='overlay';
    overlay.innerHTML='<div class="cloud-modal" role="dialog"><button id="test-motion-close">Cerrar</button></div>';
    document.body.appendChild(overlay);
    const btn=overlay.querySelector('button');let clicks=0;
    btn.addEventListener('click',()=>{clicks++;overlay.remove()});
    const modal=overlay.querySelector('[role="dialog"]');
    const anim=getComputedStyle(modal).animationName;
    btn.click();
    return {anim,clicks,closed:!document.querySelector('#test-motion-close')};
  });
  assert.equal(result.anim,'kt-safe-dialog','Modal animation should run');
  assert.equal(result.clicks,1,'Close button must trigger once');
  assert.ok(result.closed,'Modal should close without delay');
  const reduced=await browser.newPage({reducedMotion:'reduce'});
  await reduced.goto('http://127.0.0.1:8765/premium_online.html',{waitUntil:'domcontentloaded'});
  const name=await reduced.evaluate(async()=>{
    const style=document.createElement('link');style.rel='stylesheet';style.href='/prismatic_motion_v1.css';
    document.head.appendChild(style);
    await new Promise((resolve,reject)=>{style.onload=resolve;style.onerror=reject});
    document.body.setAttribute('data-kt-surface','operator');
    const overlay=document.createElement('div');overlay.id='overlay';
    overlay.innerHTML='<div class="cloud-modal" role="dialog"></div>';
    document.body.appendChild(overlay);
    return getComputedStyle(overlay.firstElementChild).animationName;
  });
  assert.equal(name,'none','Reduced motion must disable animation');
  console.log('Browser motion smoke tests passed');
 } finally {await browser.close()}
 }
})().catch(e=>{console.error(e);process.exitCode=1});
