import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import * as THREE from 'three';
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js';
const meta=JSON.parse(fs.readFileSync(new URL('./assets/model.json',import.meta.url),'utf8'));
const bytes=fs.readFileSync(new URL('./assets/model.bin',import.meta.url));
const binary=bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength);
const source=fs.readFileSync(new URL('./app.js',import.meta.url),'utf8');
const make=vm.runInNewContext(source.slice(source.indexOf('function makeGeometry('),source.indexOf('// Visual reconstruction:'))+'makeGeometry',{THREE,mergeGeometries});
assert.equal(meta.usb_connector.type,'USB Type B');assert.equal(meta.usb_connector.contacts,4);
const parts=meta.meshes.filter(m=>m.name==='USB Type B socket');assert.equal(parts.length,4);
assert.deepEqual(parts.map(p=>p.instance_count).sort((a,b)=>a-b),[1,1,1,4]);
const shield=parts.find(p=>p.color[0]===.62),geometry=make(shield,binary);
const [minX,minY,,maxX,maxY,front]=meta.usb_connector.source_bounds;
assert.ok(Math.abs(shield.bounds[5]-front)<.001);
assert.ok(Math.abs(shield.bounds[3]-shield.bounds[0]-9.6)<.002);
assert.ok(Math.abs(shield.bounds[4]-shield.bounds[1]-12.0722275)<.002);
const object=new THREE.Mesh(geometry,new THREE.MeshBasicMaterial({side:THREE.DoubleSide}));object.updateMatrixWorld();
const centre=new THREE.Vector3((minX+maxX)/2,(minY+maxY)/2,front+1);
const ray=new THREE.Raycaster(centre,new THREE.Vector3(0,0,-1),0,8);
assert.equal(ray.intersectObject(object).length,0,'The front must be a real opening, not a flat gray face');
let removed=0;
for(const mesh of meta.meshes.filter(m=>!m.assembly_detail && m.path.includes('Einsy_Rambo'))){
 const g=make(mesh,binary);removed+=(mesh.index.count-g.index.count)/3;
 assert.ok(g.getAttribute('normal').array.every(Number.isFinite));g.dispose();
}
assert.ok(removed>0,'Remove the original solid USB placeholder before adding the hollow socket');
console.log('USB B: CAD placement, hollow front, insulated insert, four contacts and removal of the original placeholder verified.');
