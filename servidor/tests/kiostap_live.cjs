// node tests/kiostap_live.cjs — simulate public snapshots without a server.
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const code=fs.readFileSync(__dirname+'/../web/kiostap_public_board_v65.js','utf8');
const nodes=new Map(),sounds=[];
function element(id){
 if(!nodes.has(id))nodes.set(id,{
  classList:{add(){},remove(){},toggle(){}},prepend(){},appendChild(){},
  replaceChildren(){},insertAdjacentHTML(){},focus(){},hidden:true
 });
 return nodes.get(id);
}
const document={
 body:element('body'),getElementById:element,querySelector:element,
 createElement:()=>element(Symbol()),createDocumentFragment:()=>element(Symbol()),
 addEventListener(){},hidden:false
};
let poll,expire,snapshot;
const context={
 document,location:{pathname:'/espera/demo',search:'?live=1'},
 window:{KiosTapSound:{play:type=>sounds.push(type)}},
 URLSearchParams,AbortController,
 setInterval(fn,time){if(time===4000)poll=fn},
 setTimeout(fn,time){if(time===5500)expire=fn},clearTimeout(){},
 fetch:async url=>({ok:true,json:async()=>url.includes('health')?{mode:'production'}:snapshot})
};
const tick=()=>new Promise(resolve=>setImmediate(resolve));
async function update(ready,preparing){
 snapshot={ready,preparing};poll();await tick();
}
(async()=>{
 snapshot={ready:[1],preparing:[2]};
 vm.runInNewContext(code,context);await tick();
 assert.deepEqual(sounds,[]);
 await update([1,2],[3,4]);
 assert.equal(element('ticket').textContent,'Pedido #2');
 await update([1,2],[3,4]);
 expire();
 assert.equal(element('ticket').textContent,'Pedido #3');
 await update([1,2,4],[]);
 assert.equal(element('ticket').textContent,'Pedido #4');
 expire();
 assert.equal(element('island').hidden,true);
 await update(null,null);
 assert.equal(element('lost').hidden,false);
 await update([1,2,4],[]);
 assert.equal(element('lost').hidden,true);
 assert.deepEqual(sounds,['ready','order','ready']);
 document.hidden=true;await update([5],[]);
 assert.equal(sounds.length,3);
 document.hidden=false;await update([5],[]);
 assert.equal(element('ticket').textContent,'Pedido #5');
 await update([],[]);
 assert.equal(element('island').hidden,true);
 console.log('KiosTap Live OK');
})().catch(e=>{console.error(e);process.exitCode=1});
