const {JSDOM}=require('jsdom');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const code=fs.readFileSync(require('node:path').join(__dirname,'../web/operator_theme_v67.js'),'utf8');
function page(saved,blocked=false){
 const dom=new JSDOM('<html><head><meta name="theme-color"></head><body><button data-op="set-theme" data-theme="light"></button><button data-op="set-theme" data-theme="dark"></button></body></html>',{url:'https://test.local',runScripts:'outside-only'});
 if(saved)dom.window.localStorage.setItem('kiostap-operator-theme',saved);
 if(blocked)Object.defineProperty(dom.window,'localStorage',{get(){throw new Error('Storage denied')}});
 dom.window.eval(code);return dom;
}
for(const saved of [null,'dark','light','invalid']){
 const dom=page(saved),w=dom.window;
 assert.equal(w.document.documentElement.dataset.ktTheme,saved==='dark'?'dark':'light');
 assert.equal(w.document.body.dataset.ktTheme,w.KiosTapTheme.read());
 w.KiosTapTheme.set('dark');assert.equal(w.localStorage.getItem('kiostap-operator-theme'),'dark');
 assert.equal(w.document.querySelector('[data-theme="dark"]').getAttribute('aria-pressed'),'true');
 w.dispatchEvent(new w.StorageEvent('storage',{key:'kiostap-operator-theme',newValue:'light'}));
 assert.equal(w.document.body.dataset.ktTheme,'light');
 assert.equal(w.document.querySelector('[data-theme="dark"]').getAttribute('aria-pressed'),'false');
 w.KiosTapTheme.set('dark');w.dispatchEvent(new w.StorageEvent('storage',{key:null,newValue:null}));
 assert.equal(w.KiosTapTheme.read(),'light');dom.window.close();
}
const denied=page(null,true);denied.window.KiosTapTheme.set('dark');
assert.equal(denied.window.KiosTapTheme.read(),'dark');denied.window.close();
console.log('Theme preference: persisted, reset, cross-tab, aria states, blocked storage passed');
