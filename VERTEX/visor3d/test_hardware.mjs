import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
const source=fs.readFileSync(new URL('./app.js',import.meta.url),'utf8');
const meta=JSON.parse(fs.readFileSync(new URL('./assets/model.json',import.meta.url),'utf8'));
const plan=JSON.parse(fs.readFileSync(new URL('./manual/hardware-placement.json',import.meta.url),'utf8'));
const binary=fs.readFileSync(new URL('./assets/model.bin',import.meta.url));
assert.equal(meta.bytes,binary.length);assert.equal(meta.hardware_inventory.count,plan.items.length);
assert.equal(plan.items.filter(i=>i.kind==='socket_screw' && i.diameter===5 && [17,22].includes(i.manual_pdf_page)).length,16);
assert.equal(plan.items.filter(i=>i.kind==='countersunk_screw').length,26);
assert.equal(plan.items.filter(i=>i.kind==='countersunk_screw' && i.manual_pdf_page===54).length,13,'The thirteen bed fixings stay unchanged');
const psuInlet=plan.items.filter(i=>i.path.some(p=>p.toUpperCase().includes('PSU PLUG')));
assert.equal(psuInlet.length,2);
for(const screw of psuInlet){
 assert.equal(screw.kind,'countersunk_screw');assert.equal(screw.diameter,3);assert.deepEqual(screw.out,[1,0,0]);
 assert.ok(Math.abs(screw.head[0]-211.8004670325)<.001,'IEC head lies on the outer plastic face, not the recessed inner bore');
 assert.deepEqual(screw.head,screw.inlet_face);
}
const psuCasing=plan.items.filter(i=>i.psu_casing_mount);
assert.equal(psuCasing.length,6);
assert.equal(psuCasing.filter(i=>Math.abs(i.head[2]+81.77)<.01).length,3);
assert.equal(psuCasing.filter(i=>Math.abs(i.head[2]+231.77)<.01).length,3);
for(const screw of psuCasing){assert.equal(screw.kind,'countersunk_screw');assert.equal(screw.diameter,4);assert.deepEqual(screw.head,screw.inlet_face);}
const psuCountersunk=plan.items.filter(i=>i.kind==='countersunk_screw' && i.diameter===3 && i.manual_pdf_page===108 && !psuInlet.includes(i));
assert.equal(psuCountersunk.length,5);
for(const screw of psuCountersunk){
 assert.equal(screw.diameter,3);assert.equal(screw.length,10);
 assert.ok(Math.abs(screw.head_recess_mm-.35)<.001);
 const recess=screw.countersink_mouth.reduce((n,v,k)=>n+(v-screw.head[k])*screw.out[k],0);
 assert.ok(Math.abs(recess-screw.head_recess_mm)<1e-6,'Countersunk head sits below the outer plastic face');
}
const psuTop=psuCountersunk.filter(i=>i.path.includes('TopMount right screw'));
assert.equal(psuTop.length,1);assert.ok(psuTop[0].out[2]>.99);assert.ok(Math.abs(psuTop[0].head[2]+41.62)<.01);
assert.equal(plan.items.filter(i=>i.kind==='socket_screw' && i.diameter===3 && i.manual_pdf_page===108).length,0,'All PSU M3 mounting screws have countersunk heads');
const screwsOnPage=page=>plan.items.filter(i=>i.kind==='socket_screw' && i.manual_pdf_page===page);
const blowerNut=plan.items.filter(i=>i.kind==='hex' && i.manual_pdf_page===98);
assert.equal(blowerNut.length,1);assert.equal(blowerNut[0].diameter,3);assert.ok(blowerNut[0].seat_locked);
const blowerScrew=screwsOnPage(98).find(i=>Math.abs(i.head[0]-blowerNut[0].head[0])<.2);
const blowerReach=blowerNut[0].head.reduce((sum,v,k)=>sum-(v-blowerScrew.head[k])*blowerScrew.out[k],0);
assert.ok(blowerReach>0 && blowerReach+blowerNut[0].length<blowerScrew.length,'M3x20 reaches through the seated rear nut');
assert.equal(screwsOnPage(47).length,2,'Both Y belt-holder M3x10 fixings must be present');
assert.equal(screwsOnPage(50).length,1);assert.equal(screwsOnPage(50)[0].length,20);
assert.equal(screwsOnPage(64).length,1,'The X tension screw must not be repeated in its clearance bore');
assert.equal(screwsOnPage(64)[0].length,25);
assert.equal(plan.items.filter(i=>i.kind==='pin' && i.manual_pdf_page===63 && i.length===14).length,1);
assert.equal(screwsOnPage(31).length,2);assert.equal(screwsOnPage(121).length,2);
const lowerBraceM5=screwsOnPage(28).filter(i=>Math.abs(i.out[0])>.99);
assert.equal(lowerBraceM5.length,2);
for(const screw of lowerBraceM5){assert.equal(screw.diameter,5);assert.equal(screw.length,12);assert.ok(Math.abs(Math.abs(screw.head[0])-205.5)<.01);assert.ok(Math.abs(screw.head[1]-79.325)<.01);}
const glandNuts=plan.items.filter(i=>i.kind==='hex' && i.manual_pdf_page===119);
assert.equal(glandNuts.length,4);
for(const nut of glandNuts){assert.ok(Math.abs(nut.head[0]+181.5219269)<.001);assert.deepEqual(nut.out,[1,0,0]);assert.ok(nut.seat_locked);}
const lcdScrews=screwsOnPage(113);assert.equal(lcdScrews.length,2);
for(const screw of lcdScrews){
 assert.equal(screw.diameter,3);assert.equal(screw.length,10);
 assert.ok(screw.out[1]>.49 && screw.out[2]<-.86,'LCD heads face the rear, away from the display glass');
 assert.ok(Math.abs(screw.head[1]+471.25097)<.02 && Math.abs(screw.head[2]+330.23798)<.02,'Heads seat on the two outer rear PCB lugs');
}
assert.deepEqual(lcdScrews.map(i=>Math.round(i.head[0]*100)/100).sort((a,b)=>a-b),[-152.04,-7.54]);
assert.ok(screwsOnPage(78)[0].out[1]<-.99,'FS-lever screw must point into its hinge from the front');
for(const screw of screwsOnPage(89))for(const fanScrew of screwsOnPage(98)){
 const delta=screw.head.map((v,k)=>v-fanScrew.head[k]);const along=delta.reduce((n,v,k)=>n+v*fanScrew.out[k],0);
 assert.ok(Math.hypot(...delta.map((v,k)=>v-along*fanScrew.out[k]))>.3,'Do not insert a second screw at the inner end of a blower mounting hole');
}
assert.equal(plan.items.filter(i=>i.kind==='socket_screw' && i.manual_pdf_page===44).length,4);
assert.equal(plan.items.filter(i=>i.kind==='socket_screw' && i.manual_pdf_page===65).length,2);
const railX=screwsOnPage(65);
assert.deepEqual(railX.map(i=>Math.round(i.head[0])).sort((a,b)=>a-b),[-163,162],'Rail X uses the second hole at each end');
const railNuts=plan.items.filter(i=>i.kind==='hex' && i.manual_pdf_page===65);
assert.equal(railNuts.length,2);for(const nut of railNuts)assert.ok(Math.abs(nut.head[1]+136.72)<.02);
const pomNuts=plan.items.filter(i=>i.kind==='hex' && i.manual_pdf_page===58);
assert.equal(pomNuts.length,4);for(const nut of pomNuts){assert.equal(nut.out[2],-1);assert.ok(nut.head[2]>85 && nut.head[2]<87);}
const rearXNuts=plan.items.filter(i=>i.kind==='hex' && i.manual_pdf_page===57);
assert.equal(rearXNuts.length,4);for(const nut of rearXNuts)assert.ok(nut.head[1]>-140 && nut.head[1]<-138,'Nuts start on the hex-pocket floor, not inside the rod clamp');
const yAxle=screwsOnPage(41).find(i=>i.diameter===3),yNut=plan.items.find(i=>i.kind==='nyloc' && i.manual_pdf_page===41);
assert.equal(yAxle.out[0],-1);assert.ok(yAxle.head[0]<-10.9);assert.ok(yNut.head[0]>9.5);assert.equal(yNut.out[0],1);
assert.ok(Math.abs(yAxle.head[1]-yNut.head[1])<.001,'Y idler head and nut follow the plastic fork axis');
assert.equal(screwsOnPage(54).length,3);assert.equal(plan.items.filter(i=>i.kind==='hex' && i.manual_pdf_page===54).length,3);
const rearExtruder=screwsOnPage(87).filter(i=>Math.abs(i.head[2]-110.57)<.1 || Math.abs(i.head[2]-58.57)<.1);
assert.equal(rearExtruder.length,3);for(const screw of rearExtruder){assert.equal(screw.length,40);assert.ok(screw.out[1]>.99);}
assert.equal(plan.items.filter(i=>i.kind==='socket_screw' && i.manual_pdf_page===71).length,8);
assert.equal(plan.items.filter(i=>i.kind==='hex' && i.diameter===12).length,12);
for(const nut of plan.items.filter(i=>i.kind==='hex' && i.diameter===12)){
 assert.ok(nut.seat_locked);assert.match(nut.evidence,/bearing plane/);
 if(nut.manual_pdf_page===34)assert.ok(Math.abs(nut.head[0])>189 && Math.abs(nut.head[0])<197);
 else if(nut.head[2]>200){assert.ok(nut.head[2]>245 && nut.head[2]<257);assert.ok(nut.out[2]<-.97);}
 else assert.ok(nut.head[2]>-279 && nut.head[2]<-271);
}
const frameScrews=plan.items.filter(i=>i.kind==='socket_screw' && i.finish==='black');assert.equal(frameScrews.length,16);
const hammerNuts=plan.items.filter(i=>i.kind==='tnut');assert.ok(hammerNuts.length>0);assert.ok(hammerNuts.every(i=>i.diameter===4 && /hammerhead/.test(i.profile_nut_type)));
const yMotor=plan.items.filter(i=>i.kind==='socket_screw' && i.diameter===3 && i.path.includes('Y MOTOR HOLDER'));
assert.equal(yMotor.length,2);for(const screw of yMotor){assert.ok(screw.out[0]>.99);assert.ok(Math.abs(screw.head[0]+1.39)<.02,'Heads belong in the plastic recess, not against the motor face');}
const lateralZ=plan.items.filter(i=>i.kind==='socket_screw' && i.diameter===4 && i.length===10 && i.path.some(p=>/Z MOTOR HOLDERS/.test(p)) && Math.abs(i.out[0])>.99);
assert.equal(lateralZ.length,6,'Three side mounting screws on each mirrored Z holder must not be collapsed into a single long bore');
for(const side of [-1,1]){
 const screws=lateralZ.filter(i=>i.head[0]*side>0);assert.equal(screws.length,3);
 assert.deepEqual(screws.map(i=>Math.round(i.head[2]*100)/100).sort((a,b)=>a-b),[-321.22,-300.22,-279.22]);
 for(const screw of screws){
  assert.equal(screw.out[0],side);
  const nut=plan.items.find(i=>i.kind==='tnut' && i.path.some(p=>/Z MOTOR HOLDERS/.test(p)) && Math.abs(i.head[1]-screw.head[1])<.01 && Math.abs(i.head[2]-screw.head[2])<.01 && i.head[0]*side>0 && Math.abs(i.out[0])>.99);
  assert.ok(nut);assert.equal(nut.diameter,4);assert.ok(nut.slot_axis);assert.equal(nut.out[0],-side);
 }
}
const fanScrews=plan.items.filter(i=>i.kind==='socket_screw' && i.manual_pdf_page===98);assert.equal(fanScrews.length,2);
const fan=meta.meshes.find(m=>m.mechanism?.id==='print_fan').mechanism;
const fit=meta.fan_alignment;assert.ok(fit);assert.equal(fit.parts.length,3);assert.ok(fit.max_mount_error_mm<.15);
const transform=p=>fit.rotation.map((row,i)=>row.reduce((n,v,k)=>n+v*p[k],fit.translation[i]));
for(let i=0;i<2;i++)assert.ok(Math.hypot(...transform(fit.source_holes[i]).map((v,k)=>v-fit.plastic_holes[i][k]))<.15);
for(let i=0;i<3;i++)for(let j=0;j<3;j++)assert.ok(Math.abs(fit.rotation[i].reduce((n,v,k)=>n+v*fit.rotation[j][k],0)-(i===j?1:0))<1e-8,'Rigid alignment must not stretch the fan');
const rotorMesh=meta.meshes.find(m=>m.mechanism?.id==='print_fan');
assert.ok(Math.hypot(...transform(rotorMesh.placement.map(row=>row[3])).map((v,k)=>v-fan.pivot[k]))<1e-8,'The rotor pivot follows the same registration as its housing');
for(const screw of fanScrews){
 assert.ok(screw.out[2]<-.7,'Blower heads face outwards; shafts point into the plastic');
 const depth=screw.head.reduce((n,v,k)=>n+(v-fan.pivot[k])*screw.out[k],0);
 assert.ok(depth>14 && depth<17,'Head seats on the external housing face');
 const mount=fit.plastic_holes.reduce((a,b)=>Math.abs(a[0]-screw.head[0])<Math.abs(b[0]-screw.head[0])?a:b);
 const delta=mount.map((v,k)=>v-screw.head[k]),along=delta.reduce((n,v,k)=>n+v*screw.out[k],0);
 assert.ok(along<0);assert.ok(Math.hypot(...delta.map((v,k)=>v-along*screw.out[k]))<.15,'Screw axis lines up with the plastic bore');
}
const threaded=plan.items.filter(i=>['socket_screw','countersunk_screw','hex','nyloc','tnut','square'].includes(i.kind)).length;
assert.equal(meta.meshes.filter(m=>m.assembly_detail).reduce((n,m)=>n+(m.threaded_count||0),0),threaded+4,'Every retained thread plus the four MOSFET terminal screws is generated');
assert.equal(plan.items.filter(i=>i.kind==='hex' && i.diameter===4 && i.path.some(p=>/SPACERS/.test(p))).length,0,'The bed screws enter the tapped carriage without loose nuts');
assert.equal(plan.items.filter(i=>i.kind==='socket_screw' && i.manual_pdf_page===95 && i.length===14).length,1,'Noctua uses one M3x14, manual page 95');
assert.equal(plan.items.filter(i=>i.kind==='socket_screw' && i.manual_pdf_page===60 && i.length===14 && i.nut==='none').length,3,'The three X motor screws are M3x14, not M3x30 with loose nuts');
for(const nut of hammerNuts){
 const screw=plan.items.find(s=>s.kind==='socket_screw' && s.path.join('/')===nut.path.join('/') && s.diameter===nut.diameter && s.out.reduce((sum,v,k)=>sum+v*nut.out[k],0)<-.99 && Math.hypot(...nut.head.map((v,k)=>{const d=nut.head.map((x,j)=>x-s.head[j]);const along=d.reduce((a,x,j)=>a+x*s.out[j],0);return d[k]-along*s.out[k];}))<.2);
 assert.ok(screw,'Nut must have a coaxial mounting screw');
 const reach=-nut.head.reduce((sum,v,k)=>sum+(v-screw.head[k])*screw.out[k],0);
 assert.ok(reach>=0 && reach<=screw.length-.5,'The actual screw must reach the profile nut');
}
for(const item of plan.items)if(['socket_screw','countersunk_screw','hex','nyloc','tnut','square'].includes(item.kind))assert.ok(item.thread_pitch_mm>0);
for(const item of plan.items){assert.ok(item.manual_pdf_page>=14 && item.manual_pdf_page<=124);assert.ok(item.head.every(Number.isFinite));assert.ok(Math.abs(Math.hypot(...item.out)-1)<1e-6);}
for(const mesh of meta.meshes.filter(m=>m.assembly_detail)){
 assert.ok(mesh.position.offset+4*mesh.position.count<=binary.length);assert.ok(mesh.index.offset+4*mesh.index.count<=binary.length);
 for(let i=0;i<mesh.index.count;i++)assert.ok(binary.readUInt32LE(mesh.index.offset+i*4)<mesh.position.count/3);
}
const classify=vm.runInNewContext(source.slice(source.indexOf('function classify('),source.indexOf('function makeGeometry('))+'classify');
const batches=new Map();
vm.runInNewContext(source.slice(source.indexOf('  for (const mesh of meta.meshes)'),source.indexOf('  for (const batch of batches.values())')),
 {meta,batches,alignment:{},groups:{static:{},bed:{},gantry:{},toolhead:{}},counts:{static:0,bed:0,gantry:0,toolhead:0},classify,mechanisms:{addBelt(){}},makeGeometry:m=>m,makeV6NozzleGeometry:()=>null,binary:null});
for(const b of batches.values())for(const mesh of b.geometries)if(mesh?.hardware)assert.equal(b.chrome,mesh.hardware_finish!=='black','Frame joint screws stay black; remaining fasteners are metal');
for(const b of batches.values())for(const mesh of b.geometries){
 if(mesh?.hardware)assert.equal(b.polished,b.chrome && mesh.hardware_screws===true,'Only screws receive the polished finish');
 if(mesh && !mesh.hardware && mesh.path.some(p=>/TRAPEZOID NUTS/.test(p))){assert.equal(b.chrome,false);assert.deepEqual(Array.from(b.color),[.01,.01,.01]);}
}
assert.ok(meta.meshes.some(m=>m.name==='Assembly electronics and cables'));
console.log('CAD-backed hardware, frame joints, tapped bed mounts, screw reach, black POM nuts, metal finishes and mesh bounds verified.');
