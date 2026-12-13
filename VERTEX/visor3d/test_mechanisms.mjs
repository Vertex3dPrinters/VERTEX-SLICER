import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import * as THREE from 'three';
import {MechanismView} from './mechanisms.js';
const meta=JSON.parse(fs.readFileSync(new URL('./assets/model.json',import.meta.url),'utf8'));
const groups=Object.fromEntries(['static','bed','gantry','toolhead'].map(k=>[k,new THREE.Group()]));
const view=new MechanismView(groups,meta);
const binary=fs.readFileSync(new URL('./assets/model.bin',import.meta.url));
for(const mesh of meta.meshes)if(mesh.mechanism){
 const d=mesh.mechanism;
 if(d.kind==='belt'){view.addBelt(d,groups.static);continue;}
 const node=new THREE.Group();
 if(d.kind==='fan'){
  const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.Float32BufferAttribute(Array.from({length:mesh.position.count},(_,i)=>binary.readFloatLE(mesh.position.offset+i*4)),3));
  g.setIndex(Array.from({length:mesh.index.count},(_,i)=>binary.readUInt32LE(mesh.index.offset+i*4)));g.computeVertexNormals();
  const rotor=new THREE.Mesh(g,new THREE.MeshStandardMaterial({color:0x202125}));rotor.position.set(...d.pivot).negate();node.add(rotor);node.position.set(...d.pivot);
 }
 view.register(d,node);
}
const origin={x:0,y:0,z:0};
const telemetry={generation:'test',e_mm:0,steps_per_mm:[100,100,400,280],fans:{hotend_rpm:60,print_rpm:120},fans_at:Date.now()/1000};
view.receive({connected:true,mechanisms:telemetry});view.update(origin,0);
view.update({x:8,y:8,z:2},.25);
const part=id=>view.parts.find(p=>p.id===id),near=(a,b)=>assert.ok(Math.abs(a-b)<1e-6,`${a} != ${b}`);
near(part('x_motor').phase,Math.PI/2);near(part('y_motor').phase,Math.PI/2);
near(part('z_left').phase,-Math.PI/2);near(part('z_right').phase,-Math.PI/2);
near(part('hotend_fan').phase,Math.PI/2);near(part('print_fan').phase,Math.PI);
telemetry.e_mm=6400/280/4;view.receive({connected:true,mechanisms:telemetry});view.update(origin,1.25);
near(part('extruder_drive').phase,Math.PI/2);near(part('extruder_idler').phase,-Math.PI/2);
telemetry.e_mm=-6400/280/4;view.receive({connected:true,mechanisms:telemetry});view.update(origin,2.25);
near(part('extruder_drive').phase,-Math.PI/2);
telemetry.fans={hotend_rpm:0,print_rpm:0};const phases=view.parts.filter(p=>p.kind==='fan').map(p=>p.phase);view.update(origin,2.5);
view.parts.filter(p=>p.kind==='fan').forEach((p,i)=>near(p.phase,phases[i]));
telemetry.fans={hotend_rpm:6000,print_rpm:6000};telemetry.fans_at=0;view.update(origin,2.75);
view.parts.filter(p=>p.kind==='fan').forEach((p,i)=>near(p.phase,phases[i]));assert.equal(view.status.hotend_rpm,null);
const impeller=part('hotend_fan').node.children.find(n=>n.name==='Noctua manufacturer impeller');assert.ok(impeller);
assert.equal(impeller.material.color.getHex(),0x202125,'The XL fan in manual page 94 has black blades, not beige retail blades');
assert.ok(impeller.geometry.getAttribute('position').count>10000);
assert.match(meta.mechanisms.noctua.rotor.source,/cdn.noctua.at/);
assert.equal(meta.mechanisms.noctua.rotor.sha256.length,64);
assert.equal(meta.mechanisms.noctua.rotor.sha256,createHash('sha256').update(fs.readFileSync(new URL('./assets/reference-parts/NF-A4x10_public-CAD.stp',import.meta.url))).digest('hex'));
impeller.geometry.computeBoundingBox();assert.ok(impeller.geometry.boundingBox.max.x<18 && impeller.geometry.boundingBox.min.x>-18);
part('hotend_fan').node.updateWorldMatrix(true,true);
const impellerBounds=new THREE.Box3().setFromObject(impeller);
assert.ok(impellerBounds.min.x>-185.01 && impellerBounds.max.x<-173.01,'Official rotor fits the existing XL housing without scaling');
assert.equal(meta.reference_hotend.parts.length,9);
for(const p of meta.reference_hotend.parts){assert.ok(p.positions.every(Number.isFinite));assert.ok(p.indices.every(i=>i>=0 && i<p.positions.length/3));}
assert.equal(meta.reference_hotend.fins,11);assert.equal(meta.reference_hotend.sink_length,42.7);
const sink=groups.toolhead.children.find(n=>n.name.startsWith('E3D V6 heatsink'));sink.geometry.computeBoundingBox();
assert.ok(Math.abs(sink.geometry.boundingBox.max.z-sink.geometry.boundingBox.min.z-42.7)<.0001);
assert.ok(Math.abs(sink.geometry.boundingBox.max.x-sink.geometry.boundingBox.min.x-22.3)<.04,'Cylinder tessellation stays within the 0.04 mm CAD deflection');
const block=groups.toolhead.children.find(n=>n.name.includes('heater block'));block.geometry.computeBoundingBox();
const blockSize=block.geometry.boundingBox.getSize(new THREE.Vector3());
for(const [actual,expected] of [[blockSize.x,16],[blockSize.y,23],[blockSize.z,11.5]])assert.ok(Math.abs(actual-expected)<.0001);
const clamp=groups.toolhead.children.find(n=>n.name.includes('rear M3 button-head'));assert.ok(clamp);
assert.equal(clamp.material.color.getHex(),0x080909,'V6 button-head screw is black');
clamp.geometry.computeBoundingBox();const clampBounds=clamp.geometry.boundingBox;
assert.ok(clampBounds.min.y>meta.reference_hotend.nozzle_tip[1]+9,'The large clamp screw faces the rear of the XL');
assert.ok(clampBounds.max.x-clampBounds.min.x>5.6,'Button head diameter is 5.7 mm');
assert.equal(meta.meshes.filter(m=>m.print_support).length,1);
const probe=meta.reference_probe;assert.equal(probe.thread_diameter,8);assert.equal(probe.thread_pitch,1);
assert.equal(probe.sha256,createHash('sha256').update(fs.readFileSync(new URL('./assets/reference-parts/RatRig-SuperPINDA.step',import.meta.url))).digest('hex'));
assert.equal(probe.parts.length,3);
const originalProbe=meta.meshes.find(m=>m.path.includes('PINDA Probe (2)') && !m.assembly_detail);
near(probe.origin[2],originalProbe.bounds[2]);near(probe.origin[2]+probe.body_height,originalProbe.bounds[5]);
const exit=groups.toolhead.children.find(n=>n.name==='SuperPINDA cable exit');exit.geometry.computeBoundingBox();
assert.ok(Math.abs(exit.geometry.boundingBox.max.z-probe.cable_route[0][2])<.001,'Cable connects to the imported STEP outlet');
const probeCable=groups.toolhead.children.find(n=>n.name==='SuperPINDA cable to extruder textile sleeve');assert.ok(probeCable);
assert.equal(exit.material,probeCable.material,'The cable outlet remains black cable, not resin');
const probeResin=groups.toolhead.children.find(n=>n.name==='SuperPINDA resin LED base');
assert.equal(probeResin.geometry.type,'LatheGeometry');
probeResin.geometry.computeBoundingBox();const resinBounds=probeResin.geometry.boundingBox;
near(resinBounds.max.x-resinBounds.min.x,probe.thread_diameter);near(resinBounds.max.y-resinBounds.min.y,.55);
const resinProfile=probeResin.geometry.parameters.points;
assert.ok(resinProfile.some(p=>p.x>3.8 && p.x<4 && p.y>.075 && p.y<.275),'LED has a curved outer edge, not a cylindrical wall');
near(probeResin.position.z,probe.origin[2]+probe.body_height+.2);
assert.ok(probeResin.material.isMeshPhysicalMaterial);assert.equal(probeResin.material.transmission,.3);
const probeNow=Date.now()/1000;
view.receive({connected:true,mechanisms:{...telemetry,probe:1,probe_at:probeNow}});view.update(origin,3);
assert.equal(view.status.probe,1);assert.equal(probeResin.material.emissiveIntensity,0);assert.equal(view.probeLight.intensity,0);
view.receive({connected:true,mechanisms:{...telemetry,probe:0,probe_at:probeNow}});view.update(origin,3.1);
assert.equal(view.status.probe,0);assert.ok(probeResin.material.emissiveIntensity>0);assert.ok(view.probeLight.intensity>0);
for(const state of [{connected:false,mechanisms:{...telemetry,probe:1,probe_at:probeNow}},
 {connected:true,mechanisms:{...telemetry,probe:1,probe_at:probeNow-3}},
 {connected:true,mechanisms:{...telemetry,probe:2,probe_at:probeNow}}]){
 view.receive(state);view.update(origin,3.2);assert.equal(view.status.probe,null);assert.equal(probeResin.material.emissiveIntensity,0);
}
view.receive({connected:true,mechanisms:telemetry});
const cableCentre=new THREE.Vector3();for(let j=0;j<10;j++)cableCentre.add(new THREE.Vector3().fromBufferAttribute(probeCable.geometry.getAttribute('position'),j));cableCentre.divideScalar(10);
assert.ok(cableCentre.distanceTo(new THREE.Vector3(...probe.cable_route[0]))<.0001,'Cable has no gap at the probe outlet');
for(const p of probe.parts){assert.ok(p.positions.every(Number.isFinite));assert.ok(p.indices.every(i=>i>=0 && i<p.positions.length/3));}
assert.equal(view.belts.length,2);
for(const belt of view.belts){
 const point=new THREE.Vector3(),tangent=new THREE.Vector3(),end=new THREE.Vector3();
 view.beltPoint(belt,0,point,tangent);view.beltPoint(belt,belt.length,end,tangent);assert.ok(point.distanceTo(end)<1e-8);
 const h=belt.drive==='x'?0:1,lateral=belt.drive==='x'?1:0;
 const a=new THREE.Vector3(),b=new THREE.Vector3(),mid=new THREE.Vector3();
 view.beltPoint(belt,0,a,tangent);view.beltPoint(belt,belt.straight,b,tangent);view.beltPoint(belt,belt.straight/2,mid,tangent);
 assert.ok(mid.distanceTo(a.clone().add(b).multiplyScalar(.5))<1e-7,'Tangent runs stay straight');
 assert.ok(Math.abs(mid.getComponent(lateral)-belt.lateral)<1e-8,'Belt stays in pulley groove plane');
 const arcStart=belt.straight,arcEnd=arcStart+belt.highArc;
 view.beltPoint(belt,(arcStart+arcEnd)/2,mid,tangent);
 near(Math.hypot(mid.getComponent(h)-belt.highCentre[0],mid.z-belt.highCentre[1]),belt.highRadius);
 for(const boundary of [belt.straight,arcEnd,arcEnd+belt.straight,belt.length]) {
  const before=new THREE.Vector3(),after=new THREE.Vector3(),t0=new THREE.Vector3(),t1=new THREE.Vector3();
  view.beltPoint(belt,boundary-1e-5,before,t0);view.beltPoint(belt,boundary+1e-5,after,t1);
  assert.ok(before.distanceTo(after)<.00003);assert.ok(t0.dot(t1)>.999999,'Straight and curved runs join tangentially');
 }
 // At the upper run the tooth centres face inward; the untextured backing stays outside.
 const tooth=new THREE.Matrix4();belt.teeth.getMatrixAt(1,tooth);
 const toothCentre=new THREE.Vector3().setFromMatrixPosition(tooth);
 const pitch=1/belt.teeth.count*belt.length+belt.lastPhase;
 view.beltPoint(belt,pitch,mid,tangent);
 const outward=new THREE.Vector3().crossVectors(tangent,belt.axial);
 assert.ok(toothCentre.sub(mid).dot(outward)<-.84);
 assert.equal(belt.width,6);
 const body=groups.static.children.find(n=>n.name===belt.id+' moving GT2 belt').children[0];
 assert.equal(body.userData.keepOpaque,true,'Frame dimming must not reveal teeth through the backing');
 const backing=body.geometry;
 const n=new THREE.Vector3().fromBufferAttribute(backing.getAttribute('normal'),0);
 view.beltPoint(belt,0,mid,tangent);
 outward.crossVectors(tangent,belt.axial);
 assert.ok(n.dot(outward)<-.2,'The outer backing faces must render from outside and occlude inner teeth');
 const array=belt.teeth.instanceMatrix.array,first=array.slice(0,16);
 view.update({x:9,y:9,z:2},3);assert.equal(belt.teeth.instanceMatrix.array,array);assert.notDeepEqual(array.slice(0,16),first);
 view.update(origin,3.1);
}
const fans=view.parts.filter(p=>p.kind==='fan'),sampleBuffers=fans.map(p=>p.blur.instanceMatrix.array);
for(const fps of [30,60,144]) {
 const measured={hotend_rpm:3600,print_rpm:6000,hotend_pwm:30,print_pwm:80};
 view.receive({connected:true,mechanisms:{...telemetry,fans:measured,fans_at:Date.now()/1000}});
 view.lastTime=10;const phases=fans.map(p=>p.phase);view.update(origin,10+1/fps);
 for(const [i,fan] of fans.entries()){
  const expected=phases[i]+measured[fan.drive+'_rpm']/60*2*Math.PI/fps*fan.sign;
  near(Math.cos(fan.phase),Math.cos(expected));near(Math.sin(fan.phase),Math.sin(expected));
  assert.equal(view.status[fan.drive+'_rpm'],measured[fan.drive+'_rpm']);
  assert.equal(fan.rotor.visible,false);assert.equal(fan.blur.visible,true);assert.equal(fan.hub.visible,true);
  assert.equal(fan.hub.material.transparent,false);assert.ok(fan.hub.position.toArray().every(Number.isFinite));
  assert.equal(fan.blur.geometry,fan.rotor.geometry,'Shutter samples reuse the actual CAD rotor');
  assert.equal(fan.blur.instanceMatrix.array,sampleBuffers[i],'Reuse the instance buffer at all frame rates');
  assert.ok(sampleBuffers[i].every(Number.isFinite));
  const a=new THREE.Matrix4(),b=new THREE.Matrix4();fan.blur.getMatrixAt(0,a);fan.blur.getMatrixAt(1,b);
  assert.equal(a.equals(b),false,'A rotor advancing a full turn per frame must still show exposure blur');
 }
}
const fanPhases=fans.map(p=>p.phase);
for(const fanData of [
 {fans:{hotend_rpm:0,print_rpm:0},fans_at:Date.now()/1000},
 {fans:{hotend_rpm:3600,print_rpm:6000},fans_at:Date.now()/1000-5},
 {fans:{hotend_pwm:255,print_pwm:255},fans_at:Date.now()/1000},
 {fans:{hotend_rpm:-1,print_rpm:60001},fans_at:Date.now()/1000}
]){
 view.receive({connected:true,mechanisms:{...telemetry,...fanData}});view.update(origin,11);
 for(const [i,fan] of fans.entries()){
  near(fan.phase,fanPhases[i]);assert.equal(fan.rotor.visible,true);assert.equal(fan.blur.visible,false);assert.equal(fan.hub.visible,false);
 }
}
console.log('Measured fan RPM at 30/60/144 FPS, real rotor exposure blur, stops/stale data, drive gears, V6 and belts verified.');
