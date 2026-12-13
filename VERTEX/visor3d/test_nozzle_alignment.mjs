import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import * as THREE from 'three';

const source=fs.readFileSync(new URL('./app.js',import.meta.url),'utf8');
const applyPose=source.slice(source.indexOf('function applyPose()'),source.indexOf('async function initialize()'));
const alignment=JSON.parse(fs.readFileSync(new URL('./assets/alignment.json',import.meta.url),'utf8'));
const groups={toolhead:new THREE.Group(),gantry:new THREE.Group(),bed:new THREE.Group()};
const tip=new THREE.Object3D();tip.position.set(...alignment.nozzle_tip_cad);groups.toolhead.add(tip);
const context={modelReady:true,alignment,groups,current:{x:150,y:150,z:0},latest:{homed:true},simulation:null};
vm.createContext(context);vm.runInContext(applyPose,context);
for(const homed of [false,true]) for(const z of [.2,3.2,134.75,425]) {
  context.latest.homed=homed;context.current.z=z;vm.runInContext('applyPose()',context);
  groups.toolhead.updateMatrixWorld(true);
  const nozzleZ=tip.getWorldPosition(new THREE.Vector3()).z;
  assert.ok(Math.abs(nozzleZ-alignment.bed_top_z-z)<1e-8,`Live nozzle floats at Z${z}: ${nozzleZ-alignment.bed_top_z-z}`);
}
context.simulation={};vm.runInContext('applyPose()',context);groups.toolhead.updateMatrixWorld(true);
assert.ok(Math.abs(tip.getWorldPosition(new THREE.Vector3()).z-alignment.bed_top_z-context.current.z-alignment.kinematic_z_offset_mm)<1e-8);
console.log('Live nozzle matches the layer plane; stop registration retained for collision replay.');
