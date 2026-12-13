import assert from 'node:assert/strict';
import * as THREE from 'three';
import {FilamentView} from './filament.js';

const bed=new THREE.Group();
const alignment={machine_to_world:{inverse:[[1,0],[0,1]],offset:[-1,-2]},bed_origin_cad:[-150,-320,-268]};
const view=new FilamentView(bed,alignment);
const label={textContent:''};
globalThis.document={getElementById:()=>label};
const segment=[1,9,18,.2,19,18,.2,.3,.2];
view.append(segment);
assert.equal(view.batches[0].count,1);
const matrix=new THREE.Matrix4();view.batches[0].getMatrixAt(0,matrix);
const centre=new THREE.Vector3().setFromMatrixPosition(matrix);
assert.ok(centre.distanceTo(new THREE.Vector3(-135,-300,-267.9))<.0001);
assert.throws(()=>view.append([1,NaN]));
const color=new THREE.Color();
view.batches[0].getColorAt(0,color);assert.ok(color.equals(view.activeColor));
view.append([2,19,18,.2,29,18,.2,.3,.2]);
view.batches[0].getColorAt(1,color);assert.ok(color.equals(view.activeColor));
view.append([3,29,18,.35,39,18,.35,.3,.15]);
for(const index of [0,1]) {
  view.batches[0].getColorAt(index,color);
  assert.ok(color.toArray().every((v,i)=>Math.abs(v-view.depositedColor.toArray()[i])<1e-7));
}
view.batches[0].getColorAt(2,color);assert.ok(color.equals(view.activeColor));
view.clear();assert.equal(view.group.children.length,0);
assert.equal(view.activeLayer.length,0);assert.equal(view.layerZ,null);
let generation='first',completed=false;
const requests=[];
globalThis.fetch=async url=>{
  requests.push(url);
  return {ok:true,json:async()=>({generation,segments:url.endsWith('=0')?[segment]:[],cursor:1,partial:false,completed})};
};
await view.update();await view.update();
assert.equal(view.batches[0].count,1);
assert.equal(label.textContent,'Filamento');
completed=true;await view.update();assert.equal(view.activeLayer.length,0);
view.batches[0].getColorAt(0,color);
assert.ok(color.toArray().every((v,i)=>Math.abs(v-view.depositedColor.toArray()[i])<1e-7));
completed=false;
generation='second';view.cursor=999;
await view.update();assert.equal(view.cursor,0);
await view.update();assert.equal(view.batches[0].count,1);
assert.equal(requests.at(-1),'/api/extrusion?after=0');
// Crossing the former 100k cap must retain already displayed geometry.
view.batches=[{count:100000}];let appended=0;
view.append=()=>{appended++;};
globalThis.fetch=async()=>({ok:true,json:async()=>({generation,segments:[[2,...segment.slice(1)]],cursor:2,partial:false,completed:false})});
await view.update();assert.equal(view.batches[0].count,100000);assert.equal(appended,1);
view.batches=[];
bed.position.y=-100;bed.updateMatrixWorld(true);
assert.equal(view.group.getWorldPosition(new THREE.Vector3()).y,-100);
view.clear();view.geometry.dispose();view.material.dispose();
console.log('Filament transform, instancing, bed motion and new-print cursor checks passed.');
