import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import * as THREE from 'three';
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js';
const source=fs.readFileSync(new URL('./app.js',import.meta.url),'utf8');
const make=vm.runInNewContext(source.slice(source.indexOf('function makeGeometry('),source.indexOf('// Visual reconstruction:'))+'makeGeometry',{THREE,mergeGeometries});
const meta=JSON.parse(fs.readFileSync(new URL('./assets/model.json',import.meta.url),'utf8'));
const mesh=meta.meshes.find(m=>m.round_spacers);assert.equal(mesh.round_spacers.length,13);
const g=make(mesh);assert.ok(g.index);assert.ok(!g.getAttribute('uv'));assert.ok(g.getAttribute('normal').array.every(Number.isFinite));
const p=g.getAttribute('position'),per=p.count/13;
for(let i=0;i<13;i++){
 const centre=mesh.round_spacers[i];let outer=0,inner=0;
 for(let j=i*per;j<(i+1)*per;j++){
  const r=Math.hypot(p.getX(j)-centre[0],p.getY(j)-centre[1]);
  if(Math.abs(r-4)<.0001)outer++;else if(Math.abs(r-2.1)<.0001)inner++;else assert.fail('Round spacer radius must remain constant');
  assert.ok(Math.abs(Math.abs(p.getZ(j)-centre[2])-5)<.0001);
 }
 assert.ok(outer && inner);
}
const knob=meta.meshes.find(m=>m.name==='MK4 xLCD knob R2');assert.ok(knob);assert.equal(knob.index.count,15008*3);
assert.equal(meta.meshes.filter(m=>m.path.includes('LCD KNOB')).length,1);assert.equal(knob.license,'GPL-2.0');
assert.equal(meta.bed_magnets.length,52);
const magnetMesh=meta.meshes.find(m=>m.name==='Heatbed neodymium magnets');
assert.ok(magnetMesh);assert.equal(magnetMesh.instance_count,52);
assert.ok(magnetMesh.path.includes('Y AXIS') && magnetMesh.path.includes('MOVABLE PARTS'),'Magnets follow the bed, not the frame');
for(const magnet of meta.bed_magnets){
 assert.deepEqual(magnet.size,[20,6,3]);
 assert.ok(magnet.centre.every(Number.isFinite));
 const [a,b]=magnet.pocket_ends,centre=magnet.centre;
 assert.ok(Math.abs(centre[0]-(a[0]+b[0])/2)<1e-8 && Math.abs(centre[1]-(a[1]+b[1])/2)<1e-8);
 const u=[Math.cos(magnet.rotation_z),Math.sin(magnet.rotation_z)];
 assert.ok(Math.abs(u[0]*(b[1]-a[1])-u[1]*(b[0]-a[0]))<1e-8,'Long side follows the measured slot');
 assert.ok(centre[2]+1.5<-269.8,'Magnets remain below the sheet and against their pocket ceiling');
}
assert.ok(Math.abs(magnetMesh.bounds[5]-magnetMesh.bounds[2]-3)<1e-4);
g.dispose();console.log('13 round hollow spacers, MK4 knob and 52 bed-following 20x6x3 mm magnets verified.');
