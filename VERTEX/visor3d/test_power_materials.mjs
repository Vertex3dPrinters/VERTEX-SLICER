import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source=fs.readFileSync(new URL('./app.js',import.meta.url),'utf8');
const meta=JSON.parse(fs.readFileSync(new URL('./assets/model.json',import.meta.url),'utf8'));
const batches=new Map();
vm.runInNewContext(source.slice(source.indexOf('  for (const mesh of meta.meshes)'),source.indexOf('  for (const batch of batches.values())')),
  {meta,batches,mechanisms:{addBelt(){}},groups:{static:{}},alignment:{},counts:{static:0},classify:()=> 'static',makeV6NozzleGeometry:()=>null,makeGeometry:mesh=>mesh,binary:null});
const connector=meta.meshes.filter(mesh=>!mesh.assembly_detail && mesh.path.includes('PSU plug + Power Panic V1'));
assert.equal(connector.length,3);
const material=mesh=>[...batches.values()].find(batch=>batch.geometries.includes(mesh));
for(const mesh of connector) {
  const batch=material(mesh);
  if(mesh.color[0]>.95)assert.equal(batch.chrome,true,'The three contacts stay metal');
  else {assert.equal(batch.chrome,false);assert.deepEqual(Array.from(batch.color),[.01,.01,.01]);}
}
for(const mesh of meta.meshes.filter(mesh=>mesh.path.includes('PSU_switch v1'))) {
  if(mesh.color[0]===mesh.color[1]) {
    assert.equal(material(mesh).chrome,false);assert.deepEqual(Array.from(material(mesh).color),[.01,.01,.01]);
  } else if(mesh.color[1]===0)assert.deepEqual(Array.from(material(mesh).color),mesh.color,'Keep the red rocker');
}
const otherGrey=meta.meshes.find(mesh=>mesh.path.includes('LEFT') && mesh.color[0]>.3 && mesh.color[0]===mesh.color[1]);
for(const mesh of meta.meshes.filter(m=>!m.hardware && m.path.some(p=>/Noctua-NF-A4x10/.test(p)))){
 assert.equal(material(mesh).chrome,false);assert.deepEqual(Array.from(material(mesh).color),[.01,.01,.01]);
}
assert.ok(otherGrey);assert.equal(material(otherGrey).chrome,true,'Housing overrides must not recolor other gray parts');
console.log('Black connector/switch housings, chrome contacts, red rocker and other chrome parts verified.');
