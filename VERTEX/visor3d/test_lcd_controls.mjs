import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source=fs.readFileSync(new URL('./app.js',import.meta.url),'utf8');
const send=source.slice(source.indexOf('async function sendControl('),source.indexOf("$('home-all').addEventListener"));
const status={classList:{remove(){},add(){}},textContent:''};
let release;const first=new Promise(resolve=>release=resolve),sent=[],waits=[];
const context=vm.createContext({Date,AbortSignal,TypeError,Promise,JSON,
 $:()=>status,refreshControls(){},setTimeout(fn,ms){waits.push(ms);return setTimeout(fn,ms);},
 async fetch(url,request){
  const body=JSON.parse(request.body);sent.push(body.key);
  if(sent.length===1)await first;
  const prior=context.latest.lcd_input_sequence;
  context.latest.lcd_input_sequence=(prior+1)%256;
  context.latest.lcd_input_changed_at=Date.now()/1000;
  context.latest.lcd_at=Date.now()/1000+1;
  return {ok:true,json:async()=>({response:{prior_sequence:prior}})};
 }});
vm.runInContext("let controlPending=false,lcdPending=false;const lcdTurns=[];let latest={connected:true,lcd:{signature:'screen'},lcd_input_sequence:255};"+send+';globalThis.sendControl=sendControl;globalThis.latest=latest;',context);
const firstTurn=context.sendControl({action:'lcd',key:'L',signature:'screen'});
await context.sendControl({action:'lcd',key:'R',signature:'screen'});
await context.sendControl({action:'lcd',key:'L',signature:'screen'});
await context.sendControl({action:'lcd',key:'C',signature:'screen'});
release();await firstTurn;
for(let i=0;i<10;i++)await new Promise(setImmediate);
assert.deepEqual(sent,['L','R','L'],'Rapid turns stay ordered; click cannot select during pending turns');
assert.equal(context.latest.lcd_input_sequence,2,'Acknowledgement wraps at 255');
assert.equal(waits.length,0,'No artificial minimum delay after acknowledgement');
let fail;const blocked=new Promise(resolve=>fail=resolve);
context.fetch=async()=>{await blocked;throw new TypeError('connection lost');};
const failed=context.sendControl({action:'lcd',key:'R',signature:'screen'});
await context.sendControl({action:'lcd',key:'L',signature:'screen'});
fail();await failed;
assert.equal(vm.runInContext('lcdTurns.length',context),0,'Connection failure cancels pending turns without retries');
assert.equal(vm.runInContext('controlPending',context),false);
console.log('Rapid LCD turns, acknowledgement wrap, click interlock, no fixed delay and cancellation on error verified.');
