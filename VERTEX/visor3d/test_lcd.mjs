import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const fills=[],context={fillStyle:'',fillRect(){fills.push(this.fillStyle);}};
const element=()=>({hidden:false,textContent:'',classes:new Set(),attributes:{},
 classList:{remove(){},toggle(){}},setAttribute(name,value){this.attributes[name]=value;}});
const canvas={...element(),width:384,height:132,getContext:()=>context};
const status=element(),placeholder=element();
const font=JSON.parse(fs.readFileSync(new URL('./assets/lcd-font.json',import.meta.url),'utf8'));
const {render,usbConnected}=vm.runInNewContext(fs.readFileSync(new URL('./lcd.js',import.meta.url),'utf8').replaceAll('export function','function')+'\n({render:renderLcd,usbConnected})',{
 document:{getElementById:id=>id==='lcd-screen'?canvas:id==='lcd-status'?status:placeholder},
 fetch:async()=>({ok:true,json:async()=>font}),Date
});
await new Promise(setImmediate);
const lcd={signature:'on',control:4,cursor:255,cells:Array(80).fill(65),glyphs:Array(64).fill(0),rows:Array(4).fill('A'.repeat(20))};
render({lcd,lcd_at:Date.now()/1000});
assert.equal(fills[0],'#0b1048');assert.ok(fills.includes('#f4faff'));assert.ok(fills.includes('#10164c'));
assert.equal(canvas.hidden,false);
fills.length=0;lcd.control=0;lcd.signature='off';render({lcd,lcd_at:Date.now()/1000});
assert.ok(!fills.includes('#f4faff'),'Do not display lit pixels when the physical LCD is off');
fills.length=0;
render({usb_connected:false,connected:true,lcd,lcd_at:Date.now()/1000});
assert.equal(status.textContent,'Desconectado');
assert.equal(canvas.hidden,false);assert.equal(placeholder.hidden,true);
assert.ok(fills.includes('#f4faff'),'The disconnected message must use illuminated bitmap pixels');
const offlineRows=canvas.attributes['aria-label'].split('\n').slice(1);
assert.equal(offlineRows[1],'     Conecta el     ');
assert.equal(offlineRows[2],'     cable USB      ');
assert.equal(usbConnected({usb_connected:true,connected:false}),true,'Firmware busy is not a USB disconnect');
assert.equal(usbConnected({usb_connected:false,connected:true}),false,'USB disconnect must override cached telemetry');
lcd.control=4;
render({usb_connected:true,connected:true,lcd,lcd_at:Date.now()/1000});
assert.equal(status.textContent,'En vivo');
assert.ok(!canvas.attributes['aria-label'].includes('Conecta el'),'Reconnect restores the real LCD');
render({usb_connected:false});
assert.equal(status.textContent,'Desconectado');assert.equal(canvas.hidden,false);
console.log('Shared LDO LCD canvas: dark blue background, white bitmap characters and display-off behavior verified.');
console.log('USB disconnected bitmap message, stale-frame replacement, firmware-busy and reconnect behavior verified.');

for(const [viewer_language,label,first,second] of [
  ['en_US','Disconnected','Connect the','USB cable'],
  ['es_ES','Desconectado','Conecta el','cable USB']
]){
  render({viewer_language,usb_connected:false});
  assert.equal(status.textContent,label);
  const rows=canvas.attributes['aria-label'].split('\n').slice(1);
  assert.deepEqual(rows.map(x=>x.trim()),['',first,second,'']);
  for(const row of rows)assert.equal(row.length,20);
}
