import assert from 'node:assert/strict';
import fs from 'node:fs';
import * as THREE from 'three';
import {printerModel,omittedOnL,variantGeometry} from './mechanisms.js';
const meta=JSON.parse(fs.readFileSync(new URL('./assets/model.json',import.meta.url)));
const data=fs.readFileSync(new URL('./assets/model.bin',import.meta.url));
const binary=data.buffer.slice(data.byteOffset,data.byteOffset+data.byteLength);
assert.equal(printerModel('L'),'L');assert.equal(printerModel('other'),'XL');
const supports=meta.meshes.filter(omittedOnL);
assert.ok(supports.length>=4);assert.ok(supports.every(m=>m.path.includes('SUPPORTS')));
assert.ok(meta.meshes.some(m=>m.path.includes('SUPPORTS') && !omittedOnL(m)),'Retain the guide anchors, not the diagonal brace mounts');
for(const mesh of meta.meshes.filter(m=>m.path.includes('ALUMINIUM PROFILES') || m.path.includes('Z SMOOTH RODS 10mm') || m.mechanism?.drive==='z' || m.path.some(p=>p.startsWith('Z TOP REINFORCEMENTS')) || (m.path.includes('LCD (2)') && m.path.includes('BLACK (1)')))) {
 const original=new THREE.BufferGeometry();
 original.setAttribute('position',new THREE.Float32BufferAttribute(new Float32Array(binary,mesh.position.offset,mesh.position.count).slice(),3));
 original.setIndex(new THREE.BufferAttribute(new Uint32Array(binary,mesh.index.offset,mesh.index.count).slice(),1));original.computeVertexNormals();original.computeBoundingBox();
 const before=original.boundingBox.clone(),g=variantGeometry(mesh,original,'L');g.computeBoundingBox();
 if(mesh.path.includes('LCD (2)')) {
   for(let i=0;i<g.index.count;i++)assert.ok(g.getAttribute('position').getY(g.index.getX(i))>=-475,'Old XL wordmark removed');
   continue;
 }
 if(mesh.path.some(p=>p.startsWith('Z TOP REINFORCEMENTS'))) {
   const p=g.getAttribute('position');
   for(let i=0;i<p.count;i++)assert.ok(p.getY(i)<=-142.001 || p.getZ(i)>=55.999 || Math.abs(p.getY(i)+142)<.001,'L has no hanging XL ear or bolt');
   continue;
 }
 assert.ok(Math.abs(g.boundingBox.max.z-(before.max.z-200))<.001,mesh.path.join('/'));
 assert.ok(Math.abs(g.boundingBox.min.z-before.min.z)<.001);
 assert.ok(g.getAttribute('position').array.every(Number.isFinite));
 if(mesh.mechanism?.drive==='z') {
   const p=g.getAttribute('position');
   const oldZ=new Set(Array.from(new Float32Array(binary,mesh.position.offset,mesh.position.count)).filter((v,i)=>i%3===2).map(z=>z.toFixed(4)));
   let untouched=0;
   for(let i=0;i<p.count;i++)if(p.getZ(i)<g.boundingBox.max.z-.1 && oldZ.has(p.getZ(i).toFixed(4)))untouched++;
   assert.ok(untouched>100,'The thread pitch must not be scaled');
 }
 g.dispose();
}
console.log('XL/L: supports removed; Z profiles, guides and screws shortened 200 mm; screw pitch and chassis preserved.');
