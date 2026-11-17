/* KiosTap Admin V50 — One shared shell, responsive sidebar and embedded tools. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const base=path.join(__dirname,'..','web');
const read=file=>fs.readFileSync(path.join(base,file),'utf8');
const root=read('business_control.html'),license=read('commercial_console.html'),plans=read('platform_plans.html'),advanced=read('platform.html'),css=read('admin_center_v47.css');
const rootJs=root.match(/<script>([\s\S]*?)<\/script>/)?.[1];
assert(rootJs,'Admin controller missing');new Function(rootJs);
const labels=['home','companies','finances','licenses','team','plans','alerts','activity'];
for(const page of labels){
 assert(rootJs.includes(page+':')||rootJs.includes(page+":'"),'Missing router page '+page);
 assert(root.includes('data-page="'+page+'"'),'Missing shared sidebar action '+page);
}
assert(root.includes("page==='licenses'||page==='plans'"),'Embed route handling missing');
assert(root.includes("page==='licenses'?'/platform/licenses?embed=1':page==='plans'?'/platform/plans?embed=1':'/platform?embed=1'"),'Module URLs not connected');
assert(root.includes('id="kt50-admin-frame"'),'Module iframe missing');
assert(root.includes("advanced:'Herramientas avanzadas'"),'Legacy advanced tools must stay accessible');
assert(root.includes("'/platform?embed=1'"),'Advanced tools must also stay inside the app');
assert(root.includes('href="#advanced"'),'Advanced tools link missing from sidebar');
assert(root.includes("event.origin!==location.origin"),'Message receiver requires same-origin');
assert(root.includes('event.source!==frame.contentWindow'),'Frame message sender verification missing');
assert(root.includes("msg.type==='kt50:height'"),'Embedded iframe needs dynamic height');
assert(root.includes("msg.type==='kt50:navigate'"),'Internal module links must stay in shell');
assert(root.includes("document.getElementById('kt50-admin-frame')?.remove()"),'Signout must unload sensitive embedded frame');
assert(!root.includes('href="/platform/licenses" class="kt47-navlink"'),'License nav should not leave the app');
assert(!root.includes('href="/platform/plans" class="kt47-navlink"'),'Plan nav should not leave the app');
assert(root.includes('href="#licenses" data-new-business="1"'),'Company registration should open module modal');
assert(root.includes('href="#plans"'),'Quick plan link should remain in the shell');
assert(root.includes('admin_center_v47.css?v=50'),'Shared responsive CSS must be cache-busted');
assert(css.includes('.kt50-embedded')&&css.includes('.kt50-frame'),'Embedded styles missing');
assert(css.includes('.kt47-navlink>span:last-child'),'Crushed sidebar label fix missing');
assert(css.includes('width:auto!important')&&css.includes('flex:1 1 auto!important'),'Sidebar labels must not inherit 23px icon width');
for(const [section,html,route] of [['licenses',license,'/platform/licenses'],['plans',plans,'/platform/plans']]){
 const inline=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(x=>x[1]);
 assert(inline.length>=3,section+': expected redirect, controller, iframe bridge');
 inline.forEach(x=>new Function(x));
 assert(inline[0].includes("params.get('embed')==='1'&&window.parent!==window"),section+': iframe mode should be explicit');
 assert(inline[0].includes("if(location.pathname==='"+route+"')location.replace("),section+': direct URL not canonicalized');
 const bridge=inline[inline.length-1];
 assert(bridge.includes("type:'kt50:height'"),section+': no viewport resizing');
 assert(bridge.includes("type:'kt50:navigate'"),section+': links leave integrated app');
 assert(!bridge.includes('document.documentElement.scrollHeight'),'Iframe height must not depend on its viewport (feedback loop)');
 assert(html.includes('admin_center_v47.css?v=50'),section+': stale CSS');
 assert(html.includes('class="kt47-navlink"'),section+': existing standalone navigation preserved for local testing');
}
// Test old bookmarks and embed opening without requiring browser/network.
for(const [section,html,canonical] of [['licenses',license,'/platform/licenses'],['plans',plans,'/platform/plans']]){
 const code=[...html.matchAll(/<script>([\s\S]*?)<\/script>/g)][0][1];
 function run(url,inside){
  let redirected='',classes=[];
  const loc=new URL(url,'https://example.test');
  const body={classList:{add(c){classes.push(c)}}};
  new Function('location','window','document','URLSearchParams',code)(
   {pathname:loc.pathname,search:loc.search,replace(to){redirected=to}},
   {parent:inside?{}:null}, {body},URLSearchParams);
  return {redirected,classes};
 }
 const direct=run('https://example.test'+canonical,false);
 assert.equal(direct.redirected,'/platform/control#'+section,section+': old bookmark not redirected');
 const embed=run('https://example.test'+canonical+'?embed=1',true);
 assert.equal(embed.redirected,'');
 assert.deepEqual(embed.classes,['kt50-embedded']);
}
assert(advanced.includes("sessionStorage.getItem('kt-platform-token')"),'Advanced tools must share admin session');
assert(advanced.includes("params.get('embed')==='1'"),'Advanced tools iframe mode missing');
assert(advanced.includes("location.pathname==='/platform'"),'Old advanced URL should lead to one app');
assert(advanced.includes("type:'kt50:height'"),'Advanced iframe height bridge missing');
assert(advanced.includes('admin_center_v47.css?v=50'),'Advanced page must load embedded styles');
console.log('ADMIN_SHELL_V50_UNIFIED_ROUTES_SIDEBAR_IFRAME_OK');
