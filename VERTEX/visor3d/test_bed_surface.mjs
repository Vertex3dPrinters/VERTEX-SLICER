import assert from 'node:assert/strict';
import * as THREE from 'three';
import {addBedSurface} from './bed_surface.js';
const bed=new THREE.Group(), texture=new THREE.Texture();
const surface=addBedSurface(bed,{bed_origin_cad:[-150,-320,-268],bed_top_z:-268},texture);
assert.deepEqual(surface.position.toArray(),[0,-170,-267.99]);
assert.equal(surface.material.map,texture);
const p=surface.geometry.getAttribute('position'), uv=surface.geometry.getAttribute('uv');
for(let i=0;i<p.count;i++) {
  assert.equal(uv.getX(i),(p.getX(i)+150)/300);
  assert.equal(uv.getY(i),(p.getY(i)+150)/300);
}
bed.position.y=-100;bed.updateMatrixWorld(true);
assert.equal(surface.getWorldPosition(new THREE.Vector3()).y,-270);
assert.equal(surface.material.depthWrite,false);
const steel=surface.children.find(child=>child.name==='Opaque steel sheet surface');
assert.ok(steel,'The transparent SVG needs an opaque sheet beneath it');
assert.equal(steel.material.transparent,false);
assert.equal(steel.material.depthWrite,true);
assert.ok(surface.position.z+steel.position.z>-268,'The sheet must occlude coplanar calibration pads');
console.log('Sheet size, orientation, CAD placement and bed following passed.');
