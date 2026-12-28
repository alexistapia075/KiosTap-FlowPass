/* Regression: admin controls use their own colors, not global green glass.
   Run: node servidor/tests/admin_contrast_v46.cjs */
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const web=path.join(__dirname,'..','web');
const load=file=>fs.readFileSync(path.join(web,file),'utf8');
const enhancer=load('visual_experience_v3.js');
const sounds=load('visual_feedback_v4.js');
const css=load('admin_contrast_v46.css');
new Function(enhancer);
new Function(sounds);
assert(enhancer.includes("if(body.dataset.ktSurface==='business-control'||body.dataset.ktSurface==='customer-order') return;"),'Admin must opt out of global glass');
assert(enhancer.includes("const targets='button,.btn"),'Other KiosTap screens retain their glass enhancer');
assert(sounds.includes("document.body.dataset.ktSurface==='business-control'"),'Admin should not have overlaying sound toggle');
const admin={documentElement:{},body:{dataset:{ktSurface:'business-control'},hasAttribute:()=>true}};
const dontTouch=()=>{throw Error('Admin should short-circuit before observers and audio initialization')};
new Function('document','matchMedia','MutationObserver','requestAnimationFrame',enhancer)(admin,dontTouch,dontTouch,dontTouch);
new Function('document','window','localStorage','MutationObserver',sounds)(admin,dontTouch,dontTouch,dontTouch);
for(const file of ['business_control.html','commercial_console.html','platform_plans.html']){
 const page=load(file);
 assert(page.includes('/admin_contrast_v46.css?v=48'),file+': missing contrast fix');
 assert(page.includes('/visual_experience_v3.js?v=46'),file+': stale glass JS');
 assert(page.includes('/visual_feedback_v4.js?v=46'),file+': stale audio JS');
 const inline=page.match(/<script>([\s\S]*?)<\/script>/);
 assert(inline,file+': missing script');
 new Function(inline[1]);
}
assert(css.includes('.company-button')&&css.includes('.company')&&css.includes('.plan'),'Admin card selectors');
assert(css.includes('background:linear-gradient(137deg,#ffffff'),'Use light cards with dark labels');
assert(css.includes('.plan.active')&&css.includes('.bc45-chip.active'),'Selected plan and filters retain contrast');
assert(css.includes('-webkit-text-fill-color'),'Safari needs explicit ink');
const control=load('business_control.html');
assert(control.includes('const changed=page!==next'),'Navigation needs route-change detection');
assert(control.includes('if(changed)window.scrollTo(0,0)'),'Navigate before rendering');
assert(control.includes('if(changed)requestAnimationFrame(()=>window.scrollTo(0,0))'),'Navigate after rendering');
console.log('ADMIN_CONTRAST_V46_ALL_PANELS_OK');
