import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import * as THREE from 'three';
const source=fs.readFileSync(new URL('./app.js',import.meta.url),'utf8');
const CableHarness=vm.runInNewContext(source.slice(source.indexOf('class CableHarness'),source.indexOf('async function initialize()'))+'\nCableHarness',{THREE});
const meta=JSON.parse(fs.readFileSync(new URL('./assets/model.json',import.meta.url),'utf8'));
const alignment=JSON.parse(fs.readFileSync(new URL('./assets/alignment.json',import.meta.url),'utf8'));
const scene=new THREE.Scene(),groups={toolhead:new THREE.Group(),bed:new THREE.Group(),gantry:new THREE.Group()};
const harness=new CableHarness(scene,groups,meta);
assert.equal(harness.cables.length,3);
assert.equal(harness.cables[2].parent,groups.gantry);
assert.deepEqual(harness.cables[2].fixed.toArray(),[-196.02,-.68,-33.82]);
assert.equal(harness.ties.length,3);
for(const tie of harness.ties)assert.equal(tie.parent,groups.toolhead);
const seated=groups.toolhead.children.find(n=>n.name==='Extruder sleeve seated in saddle');assert.ok(seated);
const port=name=>meta.meshes.find(m=>m.path.includes(name)).bounds;
const top=port('X CABLE COVER'),rear=port('Y CABLE COVER');
assert.deepEqual(harness.cables[0].fixed.toArray(),[top[3],(top[1]+top[4])/2,top[5]-7]);
assert.deepEqual(harness.cables[1].fixed.toArray(),[rear[3],rear[4]-7,(rear[2]+rear[5])/2]);
const arrays=harness.cables.map(c=>c.mesh.geometry.getAttribute('position').array);
const base=alignment.export_position;
for(const x of [0,150,297])for(const y of [-13.4,150,298])for(const z of [.15,220,425]) {
  groups.toolhead.position.set(x-base.x,0,z-base.z);groups.bed.position.y=-(y-base.y);
  groups.gantry.position.z=z-base.z;
  harness.update();
  for(const [index,cable] of harness.cables.entries()) {
    assert.ok(cable.curve.getPoint(0).distanceTo(cable.anchor.clone().add(cable.parent.position))<1e-8);
    assert.ok(cable.curve.getPoint(1).distanceTo(cable.fixed)<1e-8);
    const mouth=cable.fixed.clone().addScaledVector(cable.entry,7);
    assert.ok(cable.curve.getPoint(5/6).distanceTo(mouth)<1e-8,'Enter the CAD hole at its centre');
    assert.ok(cable.curve.getTangent(5/6).dot(cable.entry)<-.999,'Enter along the hole axis');
    assert.ok(Math.abs(harness.curveLength(cable)-cable.length)<.06,'The sleeve must bend without stretching');
    assert.equal(cable.mesh.geometry.getAttribute('position').array,arrays[index],'Reuse GPU buffers during motion');
    assert.ok(arrays[index].every(Number.isFinite));
    assert.ok(cable.mesh.geometry.getAttribute('normal').array.every(Number.isFinite));
  }
}
const versions=harness.cables.map(c=>c.mesh.geometry.getAttribute('position').version);
harness.update();assert.deepEqual(harness.cables.map(c=>c.mesh.geometry.getAttribute('position').version),versions);
groups.bed.visible=false;harness.update();assert.equal(harness.cables[1].mesh.visible,false);
assert.equal(harness.material.roughness,.96);assert.equal(harness.material.metalness,0);
assert.equal(harness.bedLed.parent,groups.bed);
assert.equal(harness.baseWiring.children.length,17);
const route=name=>harness.baseWiring.children.find(m=>m.name===name).userData.route;
for(let i=0;i<4;i++) {
  const right=route('Right Z motor wire '+i),left=route('Left Z motor wire '+i);
  assert.equal(right[0][0],167.3);assert.equal(left[0][0],-167.3);
  assert.deepEqual(right.at(-1),harness.bottomRoute[1],'Right motor joins the power sleeve after the profile clips');
  assert.ok(right.some(p=>p[0]===161.8 && p[1]===-130.84));
  assert.ok(left.some(p=>p[0]===-161.8 && p[1]===-112.5));
  const y=route('Y motor wire '+i);
  assert.deepEqual(Array.from(y[0]),[-41.315+(i%2)*2,47.094+Math.floor(i/2)*2,-340.742],'Start at the four CAD pins beneath the Y motor');
  assert.ok(y[1][2]<y[0][2] && y[2][0]<-45.425,'Exit downwards and pass outside the motor before returning to the rear profile');
  assert.ok(y.some(p=>p[0]===-146 && p[2]>-310),'Cross above the rear-left corner plastic');
  assert.ok(left.some(p=>p[0]===-163 && Math.abs(p[2]+294)<2));
  assert.ok(y.some(p=>p[0]===-163 && Math.abs(p[2]+294)<2));
}
for(let i=0;i<2;i++) {
  const lcd=route('LCD ribbon cable '+i);
  for(const y of [-292.5,-197.5,-112.5])assert.ok(lcd.some(p=>p[0]===-161.8 && p[1]===y));
  assert.ok(lcd.some(p=>p[0]===-163 && Math.abs(p[2]+294)<2));
}
const binary=fs.readFileSync(new URL('./assets/model.bin',import.meta.url));
for(const part of meta.meshes.filter(m=>!m.assembly_detail && (m.path.includes('RAMBO BOX (1)') || m.path.includes('PLASTIC PARTS (11)')))) {
  const g=new THREE.BufferGeometry();
  g.setAttribute('position',new THREE.Float32BufferAttribute(Array.from({length:part.position.count},(_,i)=>binary.readFloatLE(part.position.offset+i*4)),3));
  g.setIndex(Array.from({length:part.index.count},(_,i)=>binary.readUInt32LE(part.index.offset+i*4)));
  const cover=new THREE.Mesh(g,new THREE.MeshBasicMaterial({side:THREE.DoubleSide}));cover.updateMatrixWorld();
  for(const [x,z] of [[-196.02,-33.82],[-193.32,-33.82],[-198.72,-33.82],[-196.02,-31.12],[-196.02,-36.52]]) {
    const ray=new THREE.Raycaster(new THREE.Vector3(x,3,z),new THREE.Vector3(0,-1,0),0,11);
    assert.equal(ray.intersectObject(cover).length,0,'X motor sleeve radius must clear the measured notch and both case halves');
  }
}
const wedge=meta.meshes.find(m=>m.path.includes('Z SUPPORT') && !m.assembly_detail);
const geometry=new THREE.BufferGeometry();
geometry.setAttribute('position',new THREE.Float32BufferAttribute(Array.from({length:wedge.position.count},(_,i)=>binary.readFloatLE(wedge.position.offset+i*4)),3));
geometry.setIndex(Array.from({length:wedge.index.count},(_,i)=>binary.readUInt32LE(wedge.index.offset+i*4)));
const support=new THREE.Mesh(geometry,new THREE.MeshBasicMaterial({side:THREE.DoubleSide}));support.updateMatrixWorld();
for(const [y,z] of [[-63,-294],[-68,-294],[-58,-294],[-63,-299],[-63,-289]]) {
  const ray=new THREE.Raycaster(new THREE.Vector3(-150,y,z),new THREE.Vector3(-1,0,0),0,40);
  assert.equal(ray.intersectObject(support).length,0,'Cable bundle must pass through the CAD triangle, not its solid wall');
}
assert.ok(harness.bottomRoute.slice(2,6).every(p=>p[2]===-337),'Shared loom runs beneath the Y rails and belt');
for(const mesh of harness.baseWiring.children) {
  assert.ok(mesh.geometry.getAttribute('position').array.every(Number.isFinite));
  assert.ok(mesh.geometry.getAttribute('normal').array.every(Number.isFinite));
}
const now=Date.now()/1000;
harness.receive({connected:true,events:[{time:now,text:'ok T:215 /215 B:60 /60 @:26 B@:32'}]});harness.update();
assert.equal(harness.ledMaterial.emissiveIntensity,2);
harness.receive({connected:true,events:[{time:now+.01,text:'T:215 /215 B:60 /60 @:26 B@:0'}]});harness.update();
assert.equal(harness.ledMaterial.emissiveIntensity,0);
harness.ledPower=32;harness.ledAt=now-4;harness.update();assert.equal(harness.ledMaterial.emissiveIntensity,0);
harness.receive({connected:false,events:[{time:now+1,text:'T:215 /215 B:60 /60 B@:32'}]});harness.update();
assert.equal(harness.ledMaterial.emissiveIntensity,0);
console.log('Three textile sleeves: fixed ports, moving anchors, constant length, finite geometry and reused buffers across 27 XYZ poses verified.');
