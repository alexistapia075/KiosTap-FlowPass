'use strict';
const {setTimeout: delay}=require('node:timers/promises');
// The static test server starts in the background on the CI runner.
module.exports=async function waitForOperator(){
 const url='http://127.0.0.1:8765/premium_online.html';
 for(let attempt=0;attempt<50;attempt++){
  try{
   const response=await fetch(url,{method:'HEAD',signal:AbortSignal.timeout(2000)});
   if(!response.ok)throw Error('Operator test page returned HTTP '+response.status);
   return;
  }catch(error){
   if(error.cause?.code!=='ECONNREFUSED'||attempt===49)throw error;
   await delay(200);
  }
 }
};
