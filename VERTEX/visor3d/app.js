import {t} from './locale.js';
import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
import {renderLcd, usbConnected, offlineStatus} from './lcd.js';
import {FilamentView} from './filament.js';
import {addBedSurface} from './bed_surface.js';
import {MechanismView, printerModel, omittedOnL, variantGeometry} from './mechanisms.js';

const selectedPrinter=printerModel(document.body.dataset.printer);

const $ = id => document.getElementById(id);
const host = $('scene');
let renderer, scene, camera, controls, alignment, groups, tip, volume;
let lcdTexture, lcdSurface, lcdViewBounds;
let filament, cableHarness, mechanisms;
let modelReady = false, selectedView = 'iso', latest = null;
let simulation=null, collisionReport=null, markers;
let replay=null;
let controlPending=false;
let lcdPending=false;
const lcdTurns=[];
let sceneBounds, sceneCentre, sceneRadius;
const current = {x: 0, y: 0, z: 0}, destination = {x: 0, y: 0, z: 0};

function classify(mesh) {
  const path = (mesh.path.join('/')+'/'+mesh.name).toUpperCase();
  if (/EXTRUSOR MMU2S|MMU2S\+ EXTRUDER|EXTRUDER ASSEMBLY/.test(path)) return 'toolhead';
  if (path.includes('X AXIS')) return 'gantry';
  if (path.includes('Y AXIS') && /\/BLOCK(?: \(\d+\))?\//.test(path)) return 'bed';
  if (/VERTEX.*HEATBED|Y CARRIAGE|HEATBED CABLE COVER|Y AXIS.*MOVABLE PARTS/.test(path)) return 'bed';
  return 'static';
}

function makeGeometry(mesh, binary) {
  if(mesh.round_spacers) {
    const profile=[[2.1,-5],[4,-5],[4,5],[2.1,5],[2.1,-5]].map(([r,z])=>new THREE.Vector2(r,z));
    const parts=mesh.round_spacers.map(centre=>{const g=new THREE.LatheGeometry(profile,48).rotateX(Math.PI/2).translate(...centre);g.deleteAttribute('uv');return g;});
    const result=mergeGeometries(parts,false);parts.forEach(g=>g.dispose());return result;
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(binary, mesh.position.offset, mesh.position.count), 3));
  geometry.setIndex(new THREE.BufferAttribute(new Uint32Array(binary, mesh.index.offset, mesh.index.count), 1));
  if(!mesh.assembly_detail && mesh.path.includes('Einsy_Rambo')) {
    const bounds=[-179.9165955,-58.4864388,-41.3807678,-170.3165894,-46.4142113,-25.3633652];
    const p=geometry.getAttribute('position'),indices=[];
    const inUsb=i=>p.getX(i)>=bounds[0]-.02 && p.getX(i)<=bounds[3]+.02 && p.getY(i)>=bounds[1]-.02 && p.getY(i)<=bounds[4]+.02 && p.getZ(i)>=bounds[2]-.02 && p.getZ(i)<=bounds[5]+.02;
    for(let k=0;k<geometry.index.count;k+=3) {
      const triangle=[geometry.index.getX(k),geometry.index.getX(k+1),geometry.index.getX(k+2)];
      if(!triangle.every(inUsb))indices.push(...triangle);
    }
    geometry.setIndex(indices);
  }
  if(mesh.color[1]>.35 && mesh.color[1]>mesh.color[0]*1.5 && mesh.color[1]>mesh.color[2]*1.5) {
    // Coincident STEP facets compete for depth, especially through the translucent walls.
    const p=geometry.getAttribute('position'),seen=new Set(),indices=[];
    const vertex=i=>[p.getX(i),p.getY(i),p.getZ(i)].map(v=>v.toFixed(4)).join(',');
    for(let k=0;k<geometry.index.count;k+=3) {
      const triangle=[geometry.index.getX(k),geometry.index.getX(k+1),geometry.index.getX(k+2)];
      const vertices=triangle.map(vertex),key=vertices.slice().sort().join('|');
      if(new Set(vertices).size<3 || seen.has(key))continue;
      seen.add(key);indices.push(...triangle);
    }
    geometry.setIndex(indices);
  }
  if (mesh.normal) geometry.setAttribute('normal', new THREE.BufferAttribute(new Float32Array(binary, mesh.normal.offset, mesh.normal.count), 3));
  else geometry.computeVertexNormals();
  return geometry;
}

// Visual reconstruction: https://e3d-online.com/pages/e3d-classics-support-v6-nozzle (12.5 mm, AF7, M6x1).
function makeV6NozzleGeometry(tip) {
  const lathe=points=>new THREE.LatheGeometry(points.map(([r,z])=>new THREE.Vector2(r,z)),64).rotateX(Math.PI/2);
  const cone=lathe([[.125,0],[.5,0],[2,2],[1,2],[.125,.6],[.125,0]]);
  const hex=new THREE.Shape(),radius=(7-.3)/Math.sqrt(3);
  for(let i=0;i<6;i++){const a=i*Math.PI/3;const x=radius*Math.cos(a),y=radius*Math.sin(a);if(i)hex.lineTo(x,y);else hex.moveTo(x,y);}
  hex.closePath();const bore=new THREE.Path();bore.absarc(0,0,1,0,Math.PI*2,true);hex.holes.push(bore);
  const flats=new THREE.ExtrudeGeometry(hex,{depth:2.7,bevelEnabled:true,bevelThickness:.15,bevelSize:.15,bevelSegments:2,steps:1,curveSegments:24}).translate(0,0,2.15);
  const shank=lathe([[1,5],[2.5,5],[2.5,6.2],[2.45,6.35],[2.45,12.1],[2.25,12.5],[1,12.5],[1,5]]);
  const positions=[],indices=[],steps=768;
  for(let i=0;i<=steps;i++) {
    const turns=i/steps*5.65,angle=turns*Math.PI*2,z=6.5+turns;
    for(const [r,dz] of [[2.45,-.35],[3,0],[2.45,.35]])positions.push(r*Math.cos(angle),r*Math.sin(angle),z+dz);
    if(i<steps)for(let j=0;j<2;j++){const a=i*3+j;indices.push(a,a+1,a+3,a+1,a+4,a+3);}
  }
  const thread=new THREE.BufferGeometry();thread.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));thread.setIndex(indices);thread.computeVertexNormals();
  const parts=[cone,flats,shank,thread].map(g=>{const flat=g.index?g.toNonIndexed():g;flat.deleteAttribute('uv');return flat;});
  const geometry=mergeGeometries(parts,false);geometry.translate(...tip);
  for(const part of new Set([...parts,cone,flats,shank,thread]))part.dispose();
  return geometry;
}

function updateGroups() {
  if (!modelReady) return;
  groups.bed.visible = $('show-bed').checked;
  const nozzleOnly=$('only-nozzle').checked;
  groups.gantry.visible = $('show-gantry').checked && !nozzleOnly;
  groups.toolhead.visible = $('show-toolhead').checked || nozzleOnly;
  groups.toolhead.userData.onlyNozzle=nozzleOnly;
  for(const child of groups.toolhead.children)child.visible=!nozzleOnly || child.userData.isNozzle===true;
  if(cableHarness)for(const cable of cableHarness.cables)cable.mesh.visible=cable.parent.visible && !cable.parent.userData.onlyNozzle;
  volume.visible = $('show-volume').checked && groups.bed.visible;
  if(filament)filament.group.visible=$('show-filament').checked;
  groups.static.traverse(object => {
    if (!object.material) return;
    const dim=$('dim-frame').checked && !object.userData.keepOpaque;
    object.material.transparent = dim || !!object.userData.alphaOverlay;
    object.material.opacity = dim ? 0.22 : 1;
    object.material.depthWrite = !dim && !object.userData.alphaOverlay;
  });
}

function setView(view) {
  selectedView = view;
  document.querySelectorAll('[data-view]').forEach(button => {const active=button.dataset.view===view;button.classList.toggle('active',active);button.setAttribute('aria-pressed',String(active));});
  if (!modelReady) return;
  const target = view === 'lcd' ? lcdViewBounds.getCenter(new THREE.Vector3()) : view === 'nozzle' ? tip.getWorldPosition(new THREE.Vector3()) : sceneCentre.clone();
  let distance = view === 'nozzle' ? 220 : sceneRadius * 2.5;
  if(view==='lcd') {
    const size=lcdViewBounds.getSize(new THREE.Vector3());
    distance=1.2*Math.max(size.x/camera.aspect,Math.hypot(size.y,size.z))/(2*Math.tan(THREE.MathUtils.degToRad(camera.fov/2)));
  }
  const direction = {iso: [1.2,-1.7,1.05], front: [0,-1,0.05], top: [0,-0.01,1], nozzle: [1,-1,0.65], lcd:[0,-Math.sin(alignment.lcd_surface_cad?.rotation_x||0),Math.cos(alignment.lcd_surface_cad?.rotation_x||0)]}[view];
  controls.target.copy(target);
  camera.position.copy(target).add(new THREE.Vector3(...direction).normalize().multiplyScalar(distance));
  controls.update();
}

function worldPosition(machine) {
  const transform = alignment?.machine_to_world;
  if (!transform) return machine;
  const {inverse: a, offset: b, z_offset: z} = transform;
  const x = machine.x - b[0], y = machine.y - b[1];
  return {x: a[0][0]*x + a[0][1]*y, y: a[1][0]*x + a[1][1]*y, z: machine.z-z};
}

function applyPose() {
  if (!modelReady) return;
  if (alignment.pose_registered===false) return;
  const base = alignment.export_position;
  // Live Z uses the nozzle/sheet datum; the upper-stop offset belongs to collision replay.
  const zOffset=simulation?alignment.kinematic_z_offset_mm||0:0;
  groups.toolhead.position.set(current.x-base.x, 0, current.z-base.z+zOffset);
  groups.gantry.position.set(0, 0, current.z-base.z+zOffset);
  groups.bed.position.set(0, -(current.y-base.y), 0);
  // Tip is placed at its CAD location and translated with the toolhead.
}

class CableHarness {
  constructor(scene,groups,meta) {
    this.groups=groups;
    const bounds=name=>{
      const parts=meta.meshes.filter(mesh=>!mesh.assembly_detail && mesh.path.includes(name));
      if(!parts.length)throw new Error('Missing cable attachment: '+name);
      return [0,1,2].map(i=>Math.min(...parts.map(p=>p.bounds[i])))
        .concat([3,4,5].map(i=>Math.max(...parts.map(p=>p.bounds[i]))));
    };
    const holder=bounds('cable-holder (1)'),cover=bounds('heatbed cable cover');
    const topPort=bounds('X CABLE COVER'),rearPort=bounds('Y CABLE COVER');
    const pixels=new Uint8Array(64*64*4);
    for(let y=0;y<64;y++)for(let x=0;x<64;x++) {
      const ridge=((x+y)%16<5)!==((x-y+64)%16<5);
      const shade=(ridge?135:85)+((x*17+y*31)%13);
      const i=(y*64+x)*4;pixels.set([shade,shade,shade,255],i);
    }
    const textile=new THREE.DataTexture(pixels,64,64);
    textile.wrapS=textile.wrapT=THREE.RepeatWrapping;textile.needsUpdate=true;
    this.material=new THREE.MeshStandardMaterial({color:0x303236,map:textile,bumpMap:textile,bumpScale:.16,roughness:.96,metalness:0,side:THREE.DoubleSide});
    this.baseWiring=new THREE.Group();this.baseWiring.name='Base wiring from operator photograph';
    (groups.static||scene).add(this.baseWiring);
    const wire=(name,points,radius,material,width=0)=>{
      const curve=new THREE.CatmullRomCurve3(points.map(p=>new THREE.Vector3(...p)),false,'centripetal');
      const segments=Math.max(48,points.length*8),geometry=new THREE.TubeGeometry(curve,segments,radius,width?4:8,false);
      if(width) {
        const positions=geometry.getAttribute('position'),normal=new THREE.Vector3(),binormal=new THREE.Vector3();
        for(let i=0;i<=segments;i++) {
          const t=i/segments,p=curve.getPointAt(t),tangent=curve.getTangentAt(t);
          normal.set(Math.abs(tangent.x)<.9?1:0,Math.abs(tangent.x)<.9?0:1,0).addScaledVector(tangent,Math.abs(tangent.x)<.9?-tangent.x:-tangent.y).normalize();
          binormal.crossVectors(tangent,normal).normalize();
          for(let j=0;j<=4;j++) {
            const corner=j%4,a=(corner===0||corner===3?-1:1)*width/2,b=(corner<2?-1:1)*radius;
            positions.setXYZ(i*5+j,p.x+a*normal.x+b*binormal.x,p.y+a*normal.y+b*binormal.y,p.z+a*normal.z+b*binormal.z);
          }
        }
        geometry.computeVertexNormals();
      }
      const mesh=new THREE.Mesh(geometry,material);
      mesh.name=name;mesh.userData.route=points;this.baseWiring.add(mesh);return curve;
    };
    const insulation=color=>new THREE.MeshStandardMaterial({color,roughness:.85});
    const black=insulation(0x171819);
    // shortcut: hidden routing follows the photograph, not a measured wiring harness.
    const portal=[[-154,-63,-294],[-163,-63,-294],[-176,-63,-294],[-178,-63,-266],[-178,-63,-185]];
    this.bottomRoute=[[176,-16,-300],[161.8,-24,-323],[137,-90,-337],[55,-154,-337],[-50,-174,-337],[-145,-150,-337],[-161.8,-100,-331],[-161.8,-80,-321],...portal];
    const bottom=wire('PSU and right Z shared textile sleeve',this.bottomRoute,5,this.material);
    const uv=this.baseWiring.children[0].geometry.getAttribute('uv');
    for(let i=0;i<uv.count;i++)uv.setXY(i,uv.getX(i)*bottom.getLength()/6,uv.getY(i)*3);
    uv.needsUpdate=true;
    const colors=[0x941c1c,0x1c3b83,0x205a31,0x171819];
    const rearLeft=[[-139,69.7,-321.7],[-146,64,-308],[-157,51,-308],[-161.8,38,-321.7],[-161.8,-40,-321.7],[-161.8,-69,-321],...portal];
    for(let i=0;i<4;i++) {
      const d=(i-1.5)*1.15,mat=insulation(colors[i]);
      wire('Right Z motor wire '+i,[[167.3,-158.7+d,-305.5],[161.8,-158.7,-312+d],[161.8,-145,-321.7+d],[161.8,-130.84,-321.7+d],[161.8,-55.84,-321.7+d],this.bottomRoute[1]],.5,mat);
      wire('Left Z motor wire '+i,[[-167.3,-158.7+d,-305.5],[-161.8,-158.7,-312+d],[-161.8,-145,-321.7+d],[-161.8,-112.5,-321.7+d],[-161.8,-80,-321+d],...portal.map(p=>[p[0],p[1]+d,p[2]])],.5,mat);
      const yPin=[-41.315+(i%2)*2,47.094+Math.floor(i/2)*2,-340.742];
      wire('Y motor wire '+i,[yPin,[yPin[0],yPin[1],-345],[-49,50+d,-345],[-56,60,-332+d],[-60,69.7,-321.7+d],[-77.45,69.7,-321.7+d],[-117.45,69.7,-321.7+d],...rearLeft.map(p=>[p[0],p[1],p[2]+d])],.5,mat);
    }
    const signal=new THREE.CatmullRomCurve3([[177,11,-293],[161.8,9.17,-321.7],[161.8,40,-321.7],[146,64,-308],[139,69.7,-321.7],[102.55,69.7,-321.7],[47.55,69.7,-321.7],[-77.45,69.7,-321.7],[-117.45,69.7,-321.7],...rearLeft].map(p=>new THREE.Vector3(...p)),false,'centripetal');
    const signalLength=signal.getLength();
    for(let strand=0;strand<2;strand++) {
      const points=[];const normal=new THREE.Vector3(),binormal=new THREE.Vector3();
      for(let i=0;i<=400;i++) {
        const t=i/400,p=signal.getPointAt(t),tangent=signal.getTangentAt(t);
        normal.set(0,0,1).addScaledVector(tangent,-tangent.z).normalize();binormal.crossVectors(tangent,normal).normalize();
        const angle=t*signalLength/12*Math.PI*2+strand*Math.PI;
        p.addScaledVector(normal,.65*Math.cos(angle)).addScaledVector(binormal,.65*Math.sin(angle));points.push(p.toArray());
      }
      wire('Power out twisted '+(strand?'white':'black'),points,.48,strand?insulation(0xcfcfc7):black);
    }
    for(let i=0;i<2;i++) {
      const d=i*1.1;
      wire('LCD ribbon cable '+i,[[-96+i*12,-444,-320],[-148,-429,-324],[-161.8,-388,-321.7+d],[-161.8,-292.5,-321.7+d],[-161.8,-197.5,-321.7+d],[-161.8,-112.5,-321.7+d],[-161.8,-80,-321+d],...portal.map(p=>[p[0],p[1],p[2]+d])],.32,insulation(0x8b8c86),8);
    }
    this.ledMaterial=new THREE.MeshStandardMaterial({color:0x360600,emissive:0xff2305,emissiveIntensity:0,roughness:.3});
    this.bedLed=new THREE.Mesh(new THREE.BoxGeometry(3.2,.8,1.4),this.ledMaterial);
    this.bedLed.name='Heatbed heating indicator';this.bedLed.position.set((cover[0]+cover[3])/2,cover[1]-.15,cover[5]-5.2);groups.bed.add(this.bedLed);
    this.ledPower=0;this.ledAt=0;
    const holderX=(holder[0]+holder[3])/2;
    // The open saddle rises 5 degrees toward its rear; the sleeve rests above it.
    const saddle=y=>new THREE.Vector3(holderX,y,holder[5]+2.72+(y-holder[4])*Math.tan(5*Math.PI/180));
    const seatedStart=saddle(holder[1]+4),seatedEnd=saddle(holder[4]+1);
    const seated=new THREE.Mesh(new THREE.TubeGeometry(new THREE.LineCurve3(seatedStart,seatedEnd),1,5.2,12,false),this.material);
    seated.name='Extruder sleeve seated in saddle';groups.toolhead.add(seated);
    this.ties=[];
    for(const y of [holder[1]+6.5,holder[1]+19.5,holder[1]+33.5]) {
      const centre=saddle(y),outer=new THREE.Shape(),inner=new THREE.Path(),bottom=holder[2]+4.9;
      const loop=(path,r,inset)=>{
        path.moveTo(-3.5+inset,bottom+inset);path.lineTo(3.5-inset,bottom+inset);path.lineTo(r,centre.z-5);path.lineTo(r,centre.z);
        path.absarc(0,centre.z,r,0,Math.PI,false);path.lineTo(-r,centre.z-5);path.lineTo(-3.5+inset,bottom+inset);path.closePath();
      };
      loop(outer,5.9,0);loop(inner,5.4,.5);outer.holes.push(inner);
      const tie=new THREE.Mesh(new THREE.ExtrudeGeometry(outer,{depth:2.4,bevelEnabled:false,curveSegments:12}),new THREE.MeshStandardMaterial({color:0x171819,roughness:.85}));
      tie.rotation.x=Math.PI/2;tie.position.set(holderX,y+1.2,0);tie.name='Extruder cable tie';groups.toolhead.add(tie);this.ties.push(tie);
      const lock=new THREE.Mesh(new THREE.BoxGeometry(1.7,3,2.8),tie.material);lock.position.set(holderX+6,y,centre.z-2);groups.toolhead.add(lock);
    }
    this.cables=[
      this.makeCable(scene,'Extruder textile sleeve',groups.toolhead,seatedEnd.toArray(),
        [topPort[3],(topPort[1]+topPort[4])/2,topPort[5]-7],565,5.2,[0,0,1]),
      this.makeCable(scene,'Heatbed textile sleeve',groups.bed,[(cover[0]+cover[3])/2,cover[4]-6,(cover[2]+cover[5])/2],
        [rearPort[3],rearPort[4]-7,(rearPort[2]+rearPort[5])/2],370,3.25,[0,1,0]),
      // The X motor uses the cover's measured semicircular notch, not the extruder gland.
      this.makeCable(scene,'X motor textile sleeve',groups.gantry,[-246.438,-96.22,72],
        [-196.02,-.68,-33.82],400,2.7,[0,1,0])
    ];
    this.point=new THREE.Vector3();this.previous=new THREE.Vector3();
    this.tangent=new THREE.Vector3();this.normal=new THREE.Vector3();this.binormal=new THREE.Vector3();
    this.update();
  }
  makeCable(scene,name,parent,anchor,fixed,length,radius,entry) {
    const segments=64,sides=10,positions=new Float32Array((segments+1)*(sides+1)*3),uv=new Float32Array((segments+1)*(sides+1)*2),indices=[];
    for(let i=0;i<=segments;i++)for(let j=0;j<=sides;j++) {
      const k=i*(sides+1)+j;uv[k*2]=j/sides*3;uv[k*2+1]=i/segments*length/6;
      if(i<segments && j<sides){const b=k+sides+1;indices.push(k,b,k+1,b,b+1,k+1);}
    }
    const geometry=new THREE.BufferGeometry();geometry.setIndex(indices);
    geometry.setAttribute('position',new THREE.BufferAttribute(positions,3).setUsage(THREE.DynamicDrawUsage));
    geometry.setAttribute('normal',new THREE.BufferAttribute(new Float32Array(positions.length),3).setUsage(THREE.DynamicDrawUsage));
    geometry.setAttribute('uv',new THREE.BufferAttribute(uv,2));
    const mesh=new THREE.Mesh(geometry,this.material);mesh.name=name;mesh.frustumCulled=false;scene.add(mesh);
    return {mesh,parent,anchor:new THREE.Vector3(...anchor),fixed:new THREE.Vector3(...fixed),length,radius,segments,sides,entry:new THREE.Vector3(...entry),
      curve:new THREE.CatmullRomCurve3(Array.from({length:7},()=>new THREE.Vector3()),false,'centripetal'),start:new THREE.Vector3(),last:new THREE.Vector3(Infinity,Infinity,Infinity)};
  }
  shape(cable,bulge) {
    const p=cable.curve.points,start=cable.start,end=cable.fixed;
    p[0].copy(start);p[1].set(start.x,start.y+35,start.z+(cable.parent===this.groups.toolhead?35*Math.tan(5*Math.PI/180):8));
    p[2].lerpVectors(start,end,.32);p[2].y+=bulge;p[2].z+=35;
    p[3].lerpVectors(start,end,.72);p[3].y+=bulge;p[3].z+=35;
    p[4].copy(end).addScaledVector(cable.entry,35);p[5].copy(end).addScaledVector(cable.entry,7);p[6].copy(end);
  }
  curveLength(cable) {
    let length=0;cable.curve.getPoint(0,this.previous);
    for(let i=1;i<=64;i++){cable.curve.getPoint(i/64,this.point);length+=this.point.distanceTo(this.previous);this.previous.copy(this.point);}
    return length;
  }
  receive(state) {
    for(const event of state.events||[]) {
      const match=event.text.match(/(?:^|\s)B@:(\d+)(W?)(?:\s|$)/);
      if(match && event.time>=this.ledAt) {this.ledPower=Number(match[1]);this.ledAt=event.time;}
    }
    this.connected=state.connected;
  }
  update() {
    this.ledMaterial.emissiveIntensity=this.connected && Date.now()/1000-this.ledAt<3 && this.ledPower>0?2:0;
    for(const cable of this.cables) {
      cable.mesh.visible=cable.parent.visible && !cable.parent.userData.onlyNozzle;
      cable.start.copy(cable.anchor).add(cable.parent.position);
      if(cable.start.distanceToSquared(cable.last)<.0001)continue;
      cable.last.copy(cable.start);
      let low=0,high=cable.length;
      for(let i=0;i<15;i++) {
        const middle=(low+high)/2;this.shape(cable,middle);
        if(this.curveLength(cable)<cable.length)low=middle;else high=middle;
      }
      this.shape(cable,(low+high)/2);
      const position=cable.mesh.geometry.getAttribute('position'),normal=cable.mesh.geometry.getAttribute('normal');
      this.normal.set(1,0,0);
      for(let i=0;i<=cable.segments;i++) {
        const t=i/cable.segments;cable.curve.getPoint(t,this.point);
        cable.curve.getPoint(i===cable.segments?t-.001:t+.001,this.tangent);
        this.tangent.sub(this.point);if(i===cable.segments)this.tangent.negate();this.tangent.normalize();
        this.normal.addScaledVector(this.tangent,-this.normal.dot(this.tangent)).normalize();
        this.binormal.crossVectors(this.tangent,this.normal).normalize();
        for(let j=0;j<=cable.sides;j++) {
          const angle=j/cable.sides*Math.PI*2,cos=Math.cos(angle),sin=Math.sin(angle),k=i*(cable.sides+1)+j;
          const x=this.normal.x*cos+this.binormal.x*sin,y=this.normal.y*cos+this.binormal.y*sin,z=this.normal.z*cos+this.binormal.z*sin;
          position.setXYZ(k,this.point.x+x*cable.radius,this.point.y+y*cable.radius,this.point.z+z*cable.radius);normal.setXYZ(k,x,y,z);
        }
      }
      position.needsUpdate=normal.needsUpdate=true;
    }
  }
}

async function initialize() {
  const [metaResponse, binaryResponse, alignmentResponse] = await Promise.all([
    fetch('/assets/model.json'), fetch('/assets/model.bin'), fetch('/assets/alignment.json')]);
  if (![metaResponse,binaryResponse,alignmentResponse].every(r=>r.ok)) throw new Error('La conversión del STEP o su alineación aún no están listas. Se abrirá automáticamente al terminar.');
  const [meta, binary, configuration] = await Promise.all([metaResponse.json(),binaryResponse.arrayBuffer(),alignmentResponse.json()]);
  if (!meta.meshes.length || binary.byteLength !== meta.bytes || !meta.bytes) throw new Error('Geometría CAD incompleta. Es necesario repetir la conversión.');
  alignment = configuration;
  renderer = new THREE.WebGLRenderer({antialias: true});
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.25));
  renderer.setClearColor(0xf2f4f5);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  host.appendChild(renderer.domElement);
  scene = new THREE.Scene();
  markers = new THREE.Group(); scene.add(markers);
  camera = new THREE.PerspectiveCamera(38, 1, 2, 6000);
  camera.up.set(0,0,1);
  controls = new OrbitControls(camera,renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.12;
  scene.add(new THREE.HemisphereLight(0xffffff,0x879694,1.0));
  const sun = new THREE.DirectionalLight(0xffffff,1.5);
  sun.position.set(250,-400,800); scene.add(sun);
  const fill = new THREE.DirectionalLight(0xd3e5f0,0.5);
  fill.position.set(-500,100,350); scene.add(fill);
  groups = Object.fromEntries(['static','bed','gantry','toolhead'].map(k=>[k,new THREE.Group()]));
  Object.values(groups).forEach(group=>scene.add(group));
  const reflectionGenerator=new THREE.PMREMGenerator(renderer), reflectionRoom=new RoomEnvironment();
  const chromeEnvironment=reflectionGenerator.fromScene(reflectionRoom,0.04).texture;
  reflectionRoom.dispose(); reflectionGenerator.dispose();
  mechanisms=new MechanismView(groups,meta,chromeEnvironment);
  const batches = new Map(), counts = {static:0,bed:0,gantry:0,toolhead:0};
  for (const mesh of meta.meshes) {
    if(mesh.print_support)continue;
    if(selectedPrinter==='L' && omittedOnL(mesh))continue;
    const part = alignment.mesh_groups?.[mesh.name+'|'+mesh.path.join('/')] || classify(mesh);
    counts[part]++;
    const nozzle=part==='toolhead' && mesh.path.some(name=>/E3D V6/i.test(name)) && mesh.bounds[5]-mesh.bounds[2]<5;
    if(meta.reference_hotend && part==='toolhead' && mesh.path.some(name=>/E3D V6/i.test(name)) && !nozzle)continue;
    if(meta.reference_probe && part==='toolhead' && mesh.path.includes('PINDA Probe (2)'))continue;
    const keepOpaque=mesh.path.includes('Y AXIS') && mesh.path.some(name=>/PLASTIC PARTS|MGN12|^BLOCK(?: |$)/i.test(name));
    if(mesh.mechanism?.kind==='belt'){mechanisms.addBelt(mesh.mechanism,groups[part]);continue;}
    const sheet = part==='bed' && mesh.path.some(name=>/PEI SHEET/i.test(name));
    const low=Math.min(...mesh.color), high=Math.max(...mesh.color);
    const grey=low>.06 && high<.95 && (high-low<.03 || (Math.abs(mesh.color[0]-mesh.color[1])<.001 && high-low<.1));
    const connector=!mesh.hardware && mesh.path.includes('PSU plug + Power Panic V1');
    const pins=connector && mesh.color[0]>.95 && mesh.color[1]>.8 && mesh.color[2]>.7;
    const blackHousing=!mesh.hardware && ((connector && !pins) || (mesh.path.includes('PSU_switch v1') && grey) || mesh.path.some(name=>/Noctua-NF-A4x10/.test(name)));
    const neonPetg=!mesh.assembly_detail && mesh.color[1]>.35 && mesh.color[1]>mesh.color[0]*1.5 && mesh.color[1]>mesh.color[2]*1.5 && mesh.path.some(name=>/PLASTIC PARTS|GREEN/i.test(name));
    const pomNut=!mesh.hardware && mesh.path.some(name=>/TRAPEZOID NUTS/i.test(name));
    const color=(blackHousing || pomNut)?[.01,.01,.01]:sheet?[0.018,0.018,0.018]:mesh.color;
    const chrome=mesh.hardware_finish!=='black' && !blackHousing && !pomNut && !sheet && !!(mesh.hardware || mesh.round_spacers || pins || mesh.precision_surface || grey);
    const polished=chrome && mesh.hardware_screws===true;
    const key = part+'|'+color.join(',')+'|'+chrome+'|'+sheet+'|'+(mesh.mechanism?.id||'')+'|'+nozzle+'|'+keepOpaque+'|'+neonPetg+'|'+polished;
    if (!batches.has(key)) batches.set(key,{part,color,chrome,polished,nozzle,keepOpaque,neonPetg,mechanism:mesh.mechanism,geometries:[]});
    batches.get(key).geometries.push(nozzle?makeV6NozzleGeometry(alignment.nozzle_tip_cad):variantGeometry(mesh,makeGeometry(mesh,binary),selectedPrinter));
  }
  for (const batch of batches.values()) {
    const geometry = mergeGeometries(batch.geometries,false);
    if (!geometry) throw new Error('No se pudieron agrupar las piezas del STEP.');
    const color = batch.chrome?new THREE.Color(batch.polished?0xd9dde0:0x9da3a8):new THREE.Color(...batch.color);
    // Hue adjusted against the owner's printed PETG; printed walls scatter light.
    const material = batch.neonPetg?new THREE.MeshPhysicalMaterial({color:0x70e84e,metalness:0,roughness:.3,transmission:.48,thickness:3,ior:1.57,
      attenuationColor:0x70e84e,attenuationDistance:12,clearcoat:.25,clearcoatRoughness:.24,envMap:chromeEnvironment,envMapIntensity:.8,side:THREE.FrontSide}):new THREE.MeshStandardMaterial({color,roughness:batch.nozzle?0.28:batch.chrome?(batch.polished?.14:.44):0.64,metalness:batch.nozzle?0.85:batch.chrome?(batch.polished?1:.78):0.12,side:THREE.DoubleSide,
      ...((batch.chrome || batch.nozzle)?{envMap:chromeEnvironment,envMapIntensity:batch.polished?1.25:.65}: {})});
    const object=new THREE.Mesh(geometry,material);
    object.userData.isNozzle=batch.nozzle;object.userData.keepOpaque=batch.keepOpaque;
    if(batch.mechanism) {
      const pivot=new THREE.Group();pivot.name=batch.mechanism.id;
      pivot.position.set(...batch.mechanism.pivot);object.position.copy(pivot.position).negate();
      pivot.add(object);groups[batch.part].add(pivot);mechanisms.register(batch.mechanism,pivot);
    } else groups[batch.part].add(object);
    batch.geometries.forEach(source=>source.dispose());
  }
  if(meta.sha256==='6634f4a7a9c1014429c5d212528d3fabb43f533ad79570fb93ead58270e09f3f') {
    const texture=await new THREE.TextureLoader().loadAsync('/assets/extruder-motor-front.png');
    texture.colorSpace=THREE.SRGBColorSpace;
    texture.anisotropy=renderer.capabilities.getMaxAnisotropy();
    // UV crop excludes the surrounding CAD and fits the 41 mm rear motor cover.
    texture.repeat.set(598/texture.image.width,599/texture.image.height);
    texture.offset.set(34/texture.image.width,27/texture.image.height);
    const outline=new THREE.Shape(), h=20.5, c=3;
    [[-h+c,-h],[h-c,-h],[h,-h+c],[h,h-c],[h-c,h],[-h+c,h],[-h,h-c],[-h,-h+c]].forEach(([x,y],i)=>i?outline.lineTo(x,y):outline.moveTo(x,y));
    outline.closePath();
    const face=new THREE.ShapeGeometry(outline), positions=face.getAttribute('position'), uv=face.getAttribute('uv');
    for(let i=0;i<positions.count;i++)uv.setXY(i,positions.getX(i)/41+.5,positions.getY(i)/41+.5);
    const labelMaterial=new THREE.MeshStandardMaterial({map:texture,color:0xffffff,roughness:.64,metalness:.12});
    // Remove the photograph's lifted blacks; use the same surface response as the motor.
    labelMaterial.onBeforeCompile=shader=>{
      shader.fragmentShader=shader.fragmentShader.replace('#include <map_fragment>',
        '#include <map_fragment>\n diffuseColor.rgb = max(diffuseColor.rgb - vec3(0.035), vec3(0.0)) / 0.965;');
    };
    const label=new THREE.Mesh(face,labelMaterial);
    label.position.set(-154.514343,-223.2198,95.070702); label.rotation.x=Math.PI/2;
    groups.toolhead.add(label);
  }
  const sheetTexture=await new THREE.TextureLoader().loadAsync(selectedPrinter==='L'?'/assets/vertex-l-sheet.svg':'/assets/vertex-xl-sheet.svg');
  sheetTexture.colorSpace=THREE.SRGBColorSpace;
  sheetTexture.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy());
  addBedSurface(groups.bed,alignment,sheetTexture);
  if(selectedPrinter==='L') {
    const texture=await new THREE.TextureLoader().loadAsync('/assets/vertex-l-wordmark.svg');
    texture.colorSpace=THREE.SRGBColorSpace;
    texture.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy());
    const centre=new THREE.Vector3(-102.5,-481.626,-317.975),normal=new THREE.Vector3(0,-.5,Math.sqrt(3)/2);
    const housing=groups.static.children.find(o=>o.material?.isMeshPhysicalMaterial);
    const patch=new THREE.Mesh(new THREE.PlaneGeometry(95,12.5),housing.material.clone());
    patch.name='VERTEX L LCD housing wordmark panel';patch.rotation.x=Math.PI/6;
    patch.position.copy(centre).addScaledVector(normal,.50);groups.static.add(patch);
    const label=new THREE.Mesh(new THREE.PlaneGeometry(12*texture.image.width/texture.image.height,12),new THREE.MeshStandardMaterial({map:texture,transparent:true,depthWrite:false,roughness:.8,metalness:0,polygonOffset:true,polygonOffsetFactor:-2,polygonOffsetUnits:-2}));
    label.name='Original VERTEX L black SVG wordmark';label.rotation.x=Math.PI/6;
    label.userData.alphaOverlay=true;
    label.position.copy(centre).addScaledVector(normal,.53);groups.static.add(label);
  }
  const lcdPlacement=alignment.lcd_surface_cad;
  if(lcdPlacement && lcdPlacement.source_sha256===meta.sha256 && alignment.source_sha256===meta.sha256) {
    lcdTexture=new THREE.CanvasTexture($('lcd-screen'));
    lcdTexture.colorSpace=THREE.SRGBColorSpace;
    lcdTexture.minFilter=THREE.LinearMipmapLinearFilter;
    lcdTexture.magFilter=THREE.NearestFilter;
    lcdTexture.generateMipmaps=true;
    lcdTexture.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy());
    lcdSurface=new THREE.Mesh(new THREE.PlaneGeometry(...lcdPlacement.size),new THREE.MeshBasicMaterial({map:lcdTexture,toneMapped:false,polygonOffset:true,polygonOffsetFactor:-2,polygonOffsetUnits:-2}));
    lcdSurface.renderOrder=2;
    lcdSurface.position.set(...lcdPlacement.center);
    lcdSurface.rotation.x=lcdPlacement.rotation_x;
    lcdSurface.visible=!$('lcd-screen').hidden;
    groups.static.add(lcdSurface);
    const panelBounds=lcdPlacement.view_bounds||meta.meshes[lcdPlacement.source_mesh].bounds;
    lcdViewBounds=new THREE.Box3(new THREE.Vector3(...panelBounds.slice(0,3)),new THREE.Vector3(...panelBounds.slice(3)));
    document.querySelector('[data-view="lcd"]').disabled=false;
  }
  mechanisms.update(alignment.export_position,performance.now()/1000);
  sceneBounds = new THREE.Box3().setFromObject(groups.static);
  Object.values(groups).forEach(group=>sceneBounds.union(new THREE.Box3().setFromObject(group)));
  sceneCentre = sceneBounds.getCenter(new THREE.Vector3());
  sceneRadius = sceneBounds.getSize(new THREE.Vector3()).length()/2;
  const grid = new THREE.GridHelper(1000,25,0xc6d2d4,0xe0e6e7);
  grid.rotation.x = Math.PI/2;
  grid.position.set(sceneCentre.x,sceneCentre.y,sceneBounds.min.z-1); scene.add(grid);
  tip = new THREE.Object3D();
  tip.position.set(...alignment.nozzle_tip_cad); groups.toolhead.add(tip);
  document.querySelector('[data-view="nozzle"]').disabled=alignment.missing_extruder;
  const limits={...alignment.candidate_limits,Z:selectedPrinter==='L'?[0.15,230]:alignment.candidate_limits.Z}, vertices=[], segments=[];
  const corners=[[limits.X[0],limits.Y[0]],[limits.X[1],limits.Y[0]],[limits.X[1],limits.Y[1]],[limits.X[0],limits.Y[1]]];
  for(const z of limits.Z) for(const [x,y] of corners) {
    const point=worldPosition({x,y,z});
    vertices.push(new THREE.Vector3(alignment.bed_origin_cad[0]+point.x,alignment.bed_origin_cad[1]+point.y,alignment.bed_top_z+point.z));
  }
  for(let i=0;i<4;i++) segments.push(vertices[i],vertices[(i+1)%4],vertices[i+4],vertices[(i+1)%4+4],vertices[i],vertices[i+4]);
  volume = new THREE.LineSegments(new THREE.BufferGeometry().setFromPoints(segments),new THREE.LineBasicMaterial({color:0x5b927f,transparent:true,opacity:0.36}));
  groups.bed.add(volume);
  filament=new FilamentView(groups.bed,alignment);
  cableHarness=new CableHarness(scene,groups,meta);
  Object.assign(current,alignment.export_position); Object.assign(destination,current);
  modelReady = true;
  $('model-info').textContent = t('Modelo')+' '+selectedPrinter;
  document.title='VERTEX '+selectedPrinter+' · '+t('En vivo');
  document.querySelector('aside footer span').textContent='VERTEX '+selectedPrinter;
  $('loading').hidden = true;
  $('limits').textContent = 'Candidato · coordenadas de máquina: '+Object.entries(limits).map(([axis,range])=>`${axis} ${range.join('–')}`).join(' · ');
  updateGroups(); setView(selectedView);
  const resize = () => { const r=host.getBoundingClientRect(); renderer.setSize(r.width,r.height); camera.aspect=r.width/r.height; camera.updateProjectionMatrix(); if(selectedView==='lcd')setView('lcd'); };
  new ResizeObserver(resize).observe(host); resize();
  let previous=performance.now();
  const oldTarget=new THREE.Vector3(), nextTarget=new THREE.Vector3(), delta=new THREE.Vector3();
  function frame(now) {
    requestAnimationFrame(frame);
    const dt=Math.min((now-previous)/1000,0.1), alpha=1-Math.exp(-dt*35); previous=now;
    for(const axis of ['x','y','z']) current[axis]+=(destination[axis]-current[axis])*alpha;
    if(replay) {
      const reached=Math.hypot(...['x','y','z'].map(axis=>current[axis]-destination[axis]))<.03;
      markers.visible=reached;
      if(reached)replay.elapsed+=dt;
      if(replay.elapsed>(simulation.operator_contact?2.5:.8)) {
        replay.index++;replay.elapsed=0;
        if(replay.index<collisionReport.recorded_replay.frames.length)showSimulation(collisionReport.recorded_replay.frames[replay.index]);
        else {replay=null;$('replay-run').textContent=t('Repetir choques registrados');$('preview-result').textContent+=' · '+t(t('Reproducción terminada. La impresora no se ha movido por esta reproducción.'));}
      }
    }
    oldTarget.copy(controls.target);
    applyPose();
    cableHarness.update();
    mechanisms.update(current,now/1000);
    if(selectedView==='nozzle') { tip.getWorldPosition(nextTarget); camera.position.add(delta.copy(nextTarget).sub(oldTarget)); controls.target.copy(nextTarget); }
    controls.update(); renderer.render(scene,camera);

  }
  requestAnimationFrame(frame);
  window.vertexViewer={renderer,scene,camera,groups,counts,meta,alignment,mechanisms, get pose(){return {...current};}};
  loadCollisionPreview();
}

const markerGeometry=new THREE.SphereGeometry(3,10,8);
const markerMaterial=new THREE.MeshBasicMaterial({color:0xe33235,depthTest:false});
async function loadCollisionPreview() {
  try {
    const response=await fetch('/assets/collision-check.json',{cache:'no-store'});
    if(!response.ok)throw new Error('Análisis CAD pendiente');
    const report=await response.json();
    if(report.source_sha256!==alignment.source_sha256 || !Array.isArray(report.cases))throw new Error('Análisis de otra revisión STEP');
    for(const item of [...report.cases,...(report.recorded_replay?.frames||[])]) {
      if(!['x','y','z'].every(axis=>Number.isFinite(item.pose?.[axis])) || !Array.isArray(item.contacts) || !item.contacts.every(c=>c.point?.length===3&&c.point.every(Number.isFinite)))throw new Error('Coordenadas CAD inválidas');
    }
    collisionReport=report;
    if(report.physical_strokes) {
      const stroke=report.physical_strokes;
      $('driver-summary').textContent=`Último test entre topes: X ${stroke.X.join(' / ')} mm · Y ${stroke.Y.join(' / ')} mm. StallGuard guardado: X ${stroke.stallguard_saved.X} · Y ${stroke.stallguard_saved.Y}. No son coordenadas máximas ni voltios.`;
    }
    for(const item of report.cases) {
      const option=document.createElement('option');option.value=item.id;option.textContent=item.label; $('preview-pose').appendChild(option);
    }
    $('preview-pose').disabled=false;
    $('replay-run').disabled=!report.recorded_replay?.frames.length;
    $('preview-result').textContent='';
  } catch(error) {
    $('preview-result').textContent=error.message;
    if(!collisionReport)setTimeout(loadCollisionPreview,5000);
  }
}

function showSimulation(item) {
  simulation=item;
  markers.clear(); $('preview-parts').replaceChildren();
  markers.visible=true;
  if(simulation) {
    Object.assign(destination,simulation.pose);
    $('model-info').textContent=(replay?'REPRODUCCIÓN REGISTRADA · ':'SIMULACIÓN CAD · ')+simulation.label+' · sin mover la impresora';
    $('preview-result').textContent=replay?
      `${replay.index+1}/${collisionReport.recorded_replay.frames.length} · ${simulation.label}. ${simulation.operator_contact?'Choque observado en la prueba; parada estimada por el CAD.':'Destino registrado; movimiento ilustrativo.'} Las posiciones exactas del choque no se midieron.`:
      `XYZ ${Object.values(simulation.pose).map(v=>v.toFixed(2)).join(' / ')} mm. ${simulation.registered_contact?'Evento observado; posición de parada estimada por CAD.':simulation.contacts.length+' intersecciones nuevas; ausencia de marcas no demuestra holgura.'}`;
    for(const contact of simulation.contacts) {
      const point=[...contact.point];if(simulation.id==='x_right')point[2]+=alignment.kinematic_z_offset_mm||0;
      const marker=new THREE.Mesh(markerGeometry,markerMaterial); marker.position.set(...point);marker.renderOrder=10; markers.add(marker);
      const row=document.createElement('li');row.textContent=contact.parts.join(' ↔ ');$('preview-parts').appendChild(row);
    }
  } else {
    Object.assign(destination,latest?.homed?worldPosition(latest.position.machine):alignment.export_position);
    $('model-info').textContent=t('Seguimiento USB');
    $('preview-result').textContent='';
  }
}

$('preview-pose').addEventListener('change',()=>{
  replay=null;$('replay-run').textContent=t('Reproducir choques registrados');
  showSimulation(collisionReport?.cases.find(item=>item.id===$('preview-pose').value)||null);
});
$('replay-run').addEventListener('click',()=>{
  if(replay) {
    replay=null;$('replay-run').textContent=t('Reproducir choques registrados');$('preview-pose').value='';showSimulation(null);
  } else {
    replay={index:0,elapsed:0};$('replay-run').textContent=t('Detener reproducción');
    $('preview-pose').value='';showSimulation(collisionReport.recorded_replay.frames[0]);
  }
});

function refreshLcd(state) {
  if(renderLcd(state) && lcdTexture)lcdTexture.needsUpdate=true;
  if(lcdSurface) {
    lcdSurface.visible=!$('lcd-screen').hidden;
    lcdSurface.material.color.setScalar(!usbConnected(state) || Date.now()/1000-state.lcd_at<6?1:.55);
  }
}

function refreshStatus(state) {
  latest=state;
  document.querySelector('.port').textContent=usbConnected(state)?'USB / '+(state.port||'—'):'';
  mechanisms?.receive(state);
  cableHarness?.receive(state);
  refreshControls();
  refreshLcd(state);
  const age=state.position_at ? Math.max(0,Date.now()/1000-state.position_at) : Infinity;
  const live=state.connected && age<2;
  $('connection-dot').className='dot '+(live?'live':state.connected?'':'error');
  $('connection-text').textContent=state.command ? t('Ejecutando {command}', {command:state.command}) : live?t('En vivo'):state.connected?t('Esperando posición'):t('Sin conexión');
  if (!live && state.lcd_at && Date.now()/1000-state.lcd_at < 6) {
    $('connection-dot').className='dot live';
    const busy = state.busy && Date.now()/1000-state.busy.time < 6 ? state.busy.state : '';
    $('connection-text').textContent=busy==='paused for user'?t('Esperando confirmación'):busy?t('Firmware ocupado'):t('LCD en vivo');
  }
  const diagnosis=state.sensor_diagnostic;
  const diagnosticMotion=diagnosis && ['lift','motion'].includes(diagnosis.stage) && age<2;
  if(diagnosis) {
    const results=[t('Fallo del circuito de sensor'),t('Lectura intermitente'),t('Fallo al mover X'),t('Fallo al mover Y'),t('Sensores / ADC inestables'),t('Fallo registrado; no reproducido'),t('Chequeo omitido o interrumpido'),t('Temperatura baja / sensor')];
    $('connection-text').textContent=diagnosis.stage==='result' ? diagnosis.reason==='maxtemp_stop'?t('MAXTEMP · calentadores apagados'):results[Number(diagnosis.result)]||t('Fallo de sensor') :
      diagnosis.stage==='motion'?`${diagnosis.axis} thermistor check`:t('Diagnóstico de sensor · calentadores apagados');
    $('connection-dot').className='dot error';
  } else if(state.error) {
    $('connection-text').textContent=/MINTEMP|MAXTEMP|Heaters switched off/.test(state.error)?t('Fallo térmico · calentadores apagados'):state.error;
    $('connection-dot').className='dot error';
  }
  if(!usbConnected(state)) {
    $('connection-dot').className='dot error';
    $('connection-text').textContent=offlineStatus(state);
  }
  if(state.position && (state.homed || diagnosticMotion)) {
    const position=worldPosition(state.position.machine);
    for(const axis of ['x','y','z']) $('pos-'+axis).textContent=position[axis].toFixed(2);
    if(modelReady && (live || diagnosticMotion) && !simulation) Object.assign(destination,position);
  } else {for(const axis of ['x','y','z']) $('pos-'+axis).textContent='—';}
  $('homing-text').textContent=simulation?t('Simulación CAD'):diagnosticMotion?t('Posición del diagnóstico'):state.homed?t('Referencia XYZ activa'):t('Sin referencia XYZ');
  $('alignment-text').textContent='';
  $('serial-log').textContent=(state.error?[state.error]:[]).concat(state.logging_error?['Registro no disponible: '+state.logging_error.error]:[]).concat(state.events.slice(-7).map(e=>e.text)).join('\n');
  $('driver-data').textContent=(state.diagnostics||[]).filter(e=>!/busy:/.test(e.text)).slice(-8).map(e=>e.text).join('\n')||t('Todavía sin mediciones nuevas.');
  $('verified-range').textContent=t('Coordenadas de máquina');
}

function refreshControls() {
  const fresh=latest?.connected && Date.now()/1000-(latest.position_at||0)<2;
  const paused=latest?.busy?.state==='paused for user' && Date.now()/1000-latest.busy.time<6;
  const live=latest?.connected && Math.max(latest.position_at||0,latest.temperature_at||0,latest.lcd_at||0)>Date.now()/1000-6;
  const ready=live && !paused && !controlPending && !latest.command && !latest.sensor_diagnostic && !latest.error && !['hardware_diagnosis_only','cold_sensor_validation'].includes(latest.motion_scope);
  document.querySelectorAll('.control-panel button').forEach(button=>{
    button.disabled=!ready || (button.hasAttribute('data-jog') && (!fresh || !latest.homed));
  });
  const lcdReady=latest?.connected && usbConnected(latest) && latest.lcd && latest.lcd_input_sequence!=null && Date.now()/1000-(latest.lcd_at||0)<5 && Date.now()/1000-(latest.lcd_input_at||0)<5;
  document.querySelectorAll('[data-lcd]').forEach(button=>{button.disabled=!lcdReady || (controlPending && (!lcdPending || button.dataset.lcd==='C' || lcdTurns.length>=8));});
  for(const heater of ['nozzle','bed']) {
    const temperature=latest?.temperature;
    $(heater+'-reading').textContent=temperature && Date.now()/1000-(latest.temperature_at||0)<6 ? `${Math.round(temperature[heater])} → ${Math.round(temperature[heater+'_target'])} °C` : '—';
  }
  $('motion-hint').textContent=latest?.sensor_diagnostic || /MINTEMP|MAXTEMP|Heaters switched off/.test(latest?.error||'') ?
    t('Calentadores apagados. Revisa el sensor y reinicia antes de imprimir.'):paused?t('Usa Pulsar debajo de la pantalla para continuar.'):!latest?.homed?t('Haz Home XYZ para activar el movimiento.'):
    latest.position?.planned?.z<10?t('Sube Z a 10 mm antes de mover X o Y.'):t('Área activa: X 1–266 · Y 0–278,6 · Z 5–35 mm.');
}

async function sendControl(body) {
  if(controlPending) {
    if(lcdPending && body.action==='lcd' && ['L','R'].includes(body.key) && lcdTurns.length<8)lcdTurns.push(body.key);
    refreshControls();return;
  }
  const status=$(body.action==='lcd'?'lcd-control-status':'control-status');
  controlPending=true;lcdPending=body.action==='lcd'; refreshControls();
  status.classList.remove('error');
  status.textContent=body.action==='home'?t('Buscando origen…'):t('Enviando…');
  try {
    const response=await fetch('/api/control',{method:'POST',headers:{'Content-Type':'application/json','X-Vertex-Control':'1'},body:JSON.stringify(body),signal:AbortSignal.timeout(125000)});
    const result=await response.json();
    if(!response.ok)throw new Error(result.error||'La orden no se ha completado');
    if(body.action==='lcd') {
      const expected=(result.response.prior_sequence+1)%256;
      const deadline=Date.now()+9000;
      while(!(latest?.lcd_input_sequence===expected && (body.key!=='C' || latest.lcd_at>(latest.lcd_input_changed_at||Infinity)+.05))) {
        if(Date.now()>deadline)throw new Error(t('Sin confirmación del mando. Revisa la pantalla antes de repetir.'));
        await new Promise(resolve=>setTimeout(resolve,20));
      }
    }
    status.textContent=body.action==='lcd'?t('Mando recibido.'):body.action==='home'?t('Home completado.'):body.action==='off'?t('Calentadores apagados.'):body.action==='jog'?t('Movimiento completado.'):t('Temperatura fijada.');
    if(body.action==='preheat') {
      const temperatures={PLA:[215,60],PETG:[230,85]}[body.material];
      $('nozzle-target').value=temperatures[0]; $('bed-target').value=temperatures[1];
    }
    if(body.action==='off') {$('nozzle-target').value=0;$('bed-target').value=0;}
  } catch(error) {
    lcdTurns.length=0;
    status.classList.add('error');
    status.textContent=error.name==='TimeoutError'||error instanceof TypeError?t('Respuesta no recibida. Comprueba la impresora antes de repetir.'):error.message;
  } finally {
    controlPending=false;lcdPending=false;refreshControls();
    if(lcdTurns.length && latest?.connected)void sendControl({action:'lcd',key:lcdTurns.shift(),signature:latest.lcd.signature});
    else lcdTurns.length=0;
  }
}

$('home-all').addEventListener('click',()=>sendControl({action:'home'}));
document.querySelectorAll('[data-lcd]').forEach(button=>button.addEventListener('click',()=>sendControl({action:'lcd',key:button.dataset.lcd,signature:latest.lcd.signature})));
document.querySelectorAll('[data-jog]').forEach(button=>button.addEventListener('click',()=>sendControl({action:'jog',axis:button.dataset.jog,distance:Number(document.querySelector('input[name="jog-step"]:checked').value)*Number(button.dataset.direction)})));
document.querySelectorAll('[data-preheat]').forEach(button=>button.addEventListener('click',()=>sendControl({action:'preheat',material:button.dataset.preheat})));
$('heaters-off').addEventListener('click',()=>sendControl({action:'off'}));
for(const heater of ['nozzle','bed']) $(heater+'-form').addEventListener('submit',event=>{event.preventDefault();sendControl({action:'temperature',heater,value:Number($(heater+'-target').value)});});

async function poll() {
  try {const r=await fetch('/api/state',{cache:'no-store'}); if(!r.ok)throw new Error('USB server unavailable'); refreshStatus(await r.json());}
  catch(error) {latest=null;refreshControls();refreshLcd({usb_connected:false});$('connection-dot').className='dot error'; $('connection-text').textContent=offlineStatus({});document.querySelector('.port').textContent='';}
  setTimeout(poll,document.hidden?1000:latest?.usb_connected===false?500:50);
}
document.querySelectorAll('[data-view]').forEach(button=>button.addEventListener('click',()=>setView(button.dataset.view)));
['show-bed','show-gantry','show-toolhead','only-nozzle','dim-frame','show-volume','show-filament'].forEach(id=>$(id).addEventListener('change',updateGroups));
async function boot() {
  try {await initialize();}
  catch(error) {
    $('loading-detail').textContent=error.message;
    const pending=error.message.includes('aún no están listas');
    $('loading').querySelector('strong').textContent=pending?t('Preparando el conjunto STEP'):t('El modelo no está disponible');
    $('loading').querySelector('.spinner').hidden=!pending;
    if(pending)setTimeout(boot,5000); else console.error(error);
  }
}
boot();
poll();
async function pollFilament() {
  try {if(filament)await filament.update();}catch(error){console.warn(error.message);}
  setTimeout(pollFilament,document.hidden?1000:150);
}
pollFilament();
setInterval(async()=>{try{const r=await fetch('/assets/alignment.json',{cache:'no-store'}); if(r.ok){alignment=await r.json(); if(latest)refreshStatus(latest);}}catch{}},5000);
