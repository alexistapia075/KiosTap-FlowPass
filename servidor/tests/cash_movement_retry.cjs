// Exercise the actual legacy clients' retry helper without a server or real data.
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const assert=require('node:assert/strict');

(async()=>{
 for(const file of ['cloud.html','index.html','unified_app.js']){
  const source=fs.readFileSync(path.join(__dirname,'../web',file),'utf8');
  const helper=source.slice(source.indexOf('async function submitCashMovement('),source.indexOf('async function shiftModal('));
  assert(helper.includes('sessionStorage.setItem'));
  const data=new Map();let seq=0,behavior,requests=[];
  const storage={getItem:k=>data.get(k)||null,setItem:(k,v)=>data.set(k,v),removeItem:k=>data.delete(k)};
  function client(){
   const context=vm.createContext({sessionStorage:storage,uuid:()=>`request-${++seq}-unique`,mxn:x=>String(x),call:async(url,options)=>{
    const body=JSON.parse(options.body);requests.push(body);
    assert(data.has('kt-cash-movement:business'));
    return behavior(body);
   }});
   vm.runInContext(helper,context);
   return context.submitCashMovement;
  }
  let send=client();
  behavior=async()=>{throw new Error('Lost response');};
  await assert.rejects(send('business','shift','out',100,'Example'),/Lost response/);
  const key=requests[0].client_key;
  // Reload and changed content cannot create a second movement while uncertain.
  send=client();
  await assert.rejects(send('business','shift','out',200,'Example'),/sin confirmar/);
  assert.equal(requests.length,1);
  behavior=async()=>({ok:true,event_id:'one'});
  await send('business','shift','out',100,'Example');
  assert.equal(requests[1].client_key,key);
  assert.equal(data.size,0);
  // Separate confirmed operations can legitimately repeat an amount and reason.
  await send('business','shift','out',100,'Example');
  assert.notEqual(requests[2].client_key,key);
  behavior=async()=>{throw Object.assign(new Error('Insufficient cash'),{status:409});};
  await assert.rejects(send('business','shift','out',500,'Example'),/Insufficient/);
  assert.equal(data.size,0);
  behavior=async()=>({ok:true});
  await send('business','shift','out',200,'Example');
  // A full storage must block the request before any money can move.
  const before=requests.length;
  storage.setItem=()=>{throw new Error('Quota full');};
  await assert.rejects(send('business','shift','out',100,'Example'),/Quota full/);
  assert.equal(requests.length,before);
  console.log('PASS',file,'lost response, reload, content lock, rejection, quota');
 }
})().catch(error=>{console.error(error);process.exitCode=1;});
