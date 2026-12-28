// node tests/wallet_connect.cjs
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const html=fs.readFileSync(__dirname+'/../web/cliente.html','utf8');
const js=html.split('<script>').pop().split('</script>')[0];
new vm.Script(js);
const byId={};
function element(){
 return {children:[],style:{setProperty(){}},value:'',setAttribute(k,v){this[k]=v},
 append(x){this.children.push(x)},replaceChildren(){this.children=[]},scrollIntoView(){}};
}
for(const [,id] of html.matchAll(/ id="([^"]+)"/g))byId[id]=element();
const draw=[];
const ctx={
 document:{addEventListener(){},getElementById:id=>byId[id],createElement:element},
 URLSearchParams,location:{search:''},window:{addEventListener(){}},clearTimeout,
 KTCard:{draw:(el,b)=>draw.push(b.slug)},matchMedia:()=>({matches:false}),
};
const cards=['Café Sol','Bistró','Café Luna'].map((name,i)=>({
 name,slug:'shop'+i,program:{active:i!==2,stamps:true,title:'Club',visits:3,gift:'Café',minimum:1},
 stamps:i===0?1:4,points:0
}));
ctx.data={cards,username:'Cliente'};
vm.runInNewContext(js.split('if(!shop){KTCard.swatches')[0]+';profile=data;showCards()',ctx);
assert.equal(byId.picks.children.length,3);
assert.equal(draw.at(-1),'shop0');
byId.picks.children[1].onclick();assert.equal(draw.at(-1),'shop1');
byId.available.onclick();assert.equal(byId.picks.children.length,1);
assert.equal(draw.at(-1),'shop1');
byId.all.onclick();byId.search.value='cafe';byId.search.oninput();
assert.equal(byId.picks.children.length,2);
byId.search.value='missing';byId.search.oninput();assert.equal(byId.cards.children.length,0);
byId.search.value='Luna';byId.search.oninput();assert.equal(draw.at(-1),'shop2');
assert.equal(byId.cards.children.length,1);
console.log('Cartera OK');
