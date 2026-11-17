/* V48: a browser must actually receive the CSS linked by the admin pages.
 * Prior regression: links existed in HTML but no FastAPI route served the styles;
 * iPhone showed inline KPI text and unstyled navigation.
 */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const web=path.join(__dirname,'..','web');
const server=fs.readFileSync(path.join(__dirname,'..','server.py'),'utf8');
const read=name=>fs.readFileSync(path.join(web,name),'utf8');
const pages=['business_control.html','commercial_console.html','platform_plans.html'];
const assets=['admin_contrast_v46.css','admin_center_v47.css'];
for(const asset of assets){
 const route="@app.get('/"+asset+"')";
 assert(server.includes(route),'Missing FastAPI route for '+asset);
 const pos=server.indexOf(route);
 const routeBody=server.slice(pos,pos+400);
 assert(routeBody.includes("FileResponse(WEB/'"+asset+"'"),'CSS not returned from file '+asset);
 assert(routeBody.includes("media_type='text/css'"),'CSS content type incorrect for '+asset);
 const content=read(asset);
 assert(content.length>2000,asset+' unexpectedly tiny');
}
assert(server.includes("@app.get('/platform/control')"),'Deep links must have a valid route');
assert(server.includes("@app.get('/platform/console')"),'Older admin bookmarks must remain valid');
assert(server.includes("@app.get('/platform/licenses')"),'License console route missing');
const index=server.indexOf("@app.get('/platform/control')");
assert(server.slice(index,index+220).includes("WEB/'business_control.html'"),'/platform/control must serve dashboard');
const licenses=server.indexOf("@app.get('/platform/licenses')");
assert(server.slice(licenses,licenses+180).includes("WEB/'commercial_console.html'"),'/platform/licenses must serve license console');
const centerCSS=read('admin_center_v47.css');
assert(centerCSS.includes('.kt47-kpi')&&centerCSS.includes('.kt47-home-grid')&&centerCSS.includes('.kt47-quick-action'),'Dashboard layout must be styled');
assert(centerCSS.includes('@media(max-width:460px)')&&centerCSS.includes('@media(max-width:760px)'),'iPhone responsive rules must exist');
for(const name of pages){
 const html=read(name);
 for(const asset of assets){
  assert(html.includes('/'+asset+'?v='+(asset==='admin_center_v47.css'?'50':'48')),name+': missing cache-busted asset '+asset);
 }
 assert(!html.includes('/platform/console?new=1'),'Registration must open the license console, not dashboard');
 assert(html.includes('/admin_center_v47.css'),'Unified admin stylesheet missing in '+name);
}
const control=read('business_control.html'),plans=read('platform_plans.html'),licensesHtml=read('commercial_console.html');
assert(control.includes('href="#licenses" data-new-business="1"'),'Create-business shortcut must open license module registration');
assert(control.includes('href="#licenses"'),'Manage licenses shortcut must stay inside the shared app');
assert(licensesHtml.includes('id="new-business"'),'Real registration form missing');
assert(licensesHtml.includes("new URLSearchParams(location.search).get('new')==='1'"),'Registration deeplink not handled');
assert(plans.includes('href="/platform/licenses"'),'Plans sidebar retains a compatible license link for internal routing');
console.log('ADMIN_ASSETS_AND_CANONICAL_ROUTES_V48_OK');
