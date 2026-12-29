/* V26 bulk menu dialog test: fake data only; never contacts live tenants. */
'use strict';
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const web=path.resolve(__dirname,'../web');
const js=fs.readFileSync(path.join(web,'premium_online.js'),'utf8');
const html=fs.readFileSync(path.join(web,'premium_online.html'),'utf8');
const css=fs.readFileSync(path.join(web,'menu_import_v26.css'),'utf8');
new Function(js);
assert(html.includes('/menu_import_v26.css?v='),'CSS not linked');
assert(html.includes('/premium_online.js?v='),'JS cache not invalidated');
assert(js.includes('data-op="menu-import-open"'),'Bulk importer must appear in owner catalog');
assert(js.includes("else if(form.id==='menu-import-form')await previewMenuImport(form)"));
assert(js.includes("if(op==='menu-import-commit'){await commitMenuImport();return}"));
assert(js.includes('const fd=new FormData()'));
assert(js.includes('file&&pasted.trim()'));
assert(css.includes('.kt-menu-import-preview-table'));
let bal=0,min=0;
for(const ch of css){bal+=ch==='{'?1:ch==='}'?-1:0;min=Math.min(min,bal)}
assert.equal(bal,0);assert.equal(min,0);
const start=js.indexOf('function openMenuImporter(){');
const end=js.indexOf('function productEditor(p=null){',start);
assert(start>=0&&end>start);
const code=js.slice(start,end);
const state={modal:null,bid:'test-company',products:[]};
let captured='',rendered='',lastApi='',created=0,refreshes=0,alerts=[],closed=0;
const root={innerHTML:'',textContent:''};
const document={
 getElementById:id=>id==='menu-import-preview'?root:null,
 createElement:()=>({click(){},remove(){}}),
 body:{appendChild(){}}
};
const esc=s=>String(s??'').replace(/</g,'&lt;');
const fns=new Function('state','can','showModal','document','esc','mxn','api','refresh','notice','closeModal','fetch','FormData','AbortController','URL','Blob','setTimeout','clearTimeout',
 'function uiIcon(name){return name} let menuImportPreview=null;'+code+
 ';return {openMenuImporter,showMenuImportPreview,commitMenuImport,getPreview:()=>menuImportPreview}')(
 state,()=>true,html=>captured=html,document,esc,
 amount=>'$'+(amount/100).toFixed(2),
 async(path,method,payload)=>{lastApi=path;created=payload.products.length;return {created,skipped_duplicate:0}},
 async()=>refreshes++,msg=>alerts.push(msg),()=>{closed++;state.modal=null},
 async()=>({ok:true,json:async()=>({})}),class {},class {},{createObjectURL:()=>'',revokeObjectURL(){}},class {},()=>0,()=>{}
);
(async()=>{
 fns.openMenuImporter();
 assert.equal(state.modal,'menu-import');
 assert(captured.includes('id="menu-import-form"'));
 assert(captured.includes('name="text"'));
 assert(captured.includes('type="file"'));
 assert(captured.includes('menu-import-template'));
 assert(captured.includes('Importar menú de una vez'));
 fns.showMenuImportPreview({
  products:[{name:'Café',category:'Bebidas',price_cents:5000,available:true,description:''}],
  rows:[{line:1,name:'Café',category:'Bebidas',price_cents:5000,status:'ready'},
        {line:2,name:'<script>',category:'Bebidas',status:'error',message:'Precio inválido'}],
  ready_count:1,duplicate_count:0,error_count:1
 });
 assert(root.innerHTML.includes('1 para importar'));
 assert(root.innerHTML.includes('Importar 1 productos'));
 assert(!root.innerHTML.includes('<script>'),'Escaping broken in preview');
 assert.equal(fns.getPreview().bid,'test-company');
 await fns.commitMenuImport();
 assert.equal(lastApi,'/businesses/test-company/products/import');
 assert.equal(created,1);assert.equal(refreshes,1);assert.equal(closed,1);
 assert.equal(state.modal,null);assert(alerts.some(x=>x.includes('1 productos')));
 console.log('MENU_IMPORT_V26_BROWSER_LOGIC_OK');
})().catch(err=>{console.error(err);process.exitCode=1});
