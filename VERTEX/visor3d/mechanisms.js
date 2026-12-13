import * as THREE from 'three';

const TAU=Math.PI*2;
export class MechanismView {
  constructor(groups,meta,environment) {
    this.groups=groups;this.config=meta.mechanisms;this.parts=[];this.belts=[];
    this.pulleys=new Map(meta.meshes.filter(m=>m.mechanism?.kind==='rotate' && ['x','y'].includes(m.mechanism.drive)).map(m=>[m.mechanism.id,m.mechanism]));
    this.origin=null;this.e=0;this.eTarget=0;this.generation=null;this.lastTime=null;
    this.telemetry=null;this.status={hotend_rpm:null,print_rpm:null,probe:null};this.environment=environment;
    this.metal=new THREE.MeshStandardMaterial({color:0x9da3a8,metalness:.78,roughness:.44,...(environment?{envMap:environment,envMapIntensity:.65}:{})});
    this.black=new THREE.MeshStandardMaterial({color:0x121416,roughness:.9});
    this.matrix=new THREE.Matrix4();this.rotation=new THREE.Quaternion();this.normal=new THREE.Vector3();
    this.point=new THREE.Vector3();this.tangent=new THREE.Vector3();this.axial=new THREE.Vector3();this.scale=new THREE.Vector3(1,1,1);
    this.addNoctua();this.addDriveGear();this.addHotend(meta.reference_hotend);this.addHotend(meta.reference_probe,true);
    if(meta.reference_probe) {
      const p=meta.reference_probe,curve=new THREE.CatmullRomCurve3(p.cable_route.map(v=>new THREE.Vector3(...v)),false,'centripetal');
      const cable=new THREE.Mesh(new THREE.TubeGeometry(curve,96,p.cable_radius,10,false),this.black);
      cable.name='SuperPINDA cable to extruder textile sleeve';this.groups.toolhead.add(cable);
    }
  }
  register(description,node) {
    const part={...description,node,axis:new THREE.Vector3(...description.axis).normalize(),phase:0};
    if(part.id==='x_motor' || part.id==='y_motor') {
      const axial=part.drive==='x'?'y':'x',idler=this.pulleys.get(part.drive+'_idler');
      // Groove centres differ from the hub/bounding-box centres in this CAD export.
      const groove=description.pivot[axial==='x'?0:1]+(part.drive==='x'?2.55:-2.55);
      node.position[axial]+=idler.pivot[axial==='x'?0:1]-groove;
    }
    if(part.id==='x_idler')part.radius=6.05+1.225;
    if(part.id==='y_idler')part.radius=6.1+1.225;
    this.parts.push(part);
    if(part.kind==='fan') {
      const rotor=node.children.find(child=>child.isMesh);
      rotor.updateMatrix();part.rotor=rotor;part.sourceMatrix=rotor.matrix.clone();
      const material=rotor.material.clone();material.transparent=true;material.opacity=1/17;material.depthWrite=false;
      part.blur=new THREE.InstancedMesh(rotor.geometry,material,17);
      part.blur.name='Measured RPM shutter samples';part.blur.visible=false;part.blur.frustumCulled=false;
      part.blur.instanceMatrix.setUsage(THREE.DynamicDrawUsage);node.add(part.blur);
      // The hub is rotationally symmetric and must remain opaque during the exposure.
      const radius=part.drive==='hotend'?9.1:11.4,p=rotor.geometry.getAttribute('position');let low=Infinity,high=-Infinity;
      for(let i=0;i<p.count;i++) {
        this.point.fromBufferAttribute(p,i).applyMatrix4(part.sourceMatrix);
        const axial=this.point.dot(part.axis);
        if(this.point.lengthSq()-axial*axial<radius*radius+.01){low=Math.min(low,axial);high=Math.max(high,axial);}
      }
      part.hub=new THREE.Mesh(new THREE.CylinderGeometry(radius,radius,Math.max(.1,high-low),40),rotor.material);
      part.hub.quaternion.setFromUnitVectors(new THREE.Vector3(0,1,0),part.axis);
      part.hub.position.copy(part.axis).multiplyScalar((low+high)/2);part.hub.visible=false;node.add(part.hub);
    }
    return part;
  }
  addNoctua() {
    const config=this.config.noctua,frame=new THREE.Group();frame.position.set(...config.center);
    frame.position.set(...config.rotor_center);
    frame.quaternion.setFromUnitVectors(new THREE.Vector3(0,0,1),new THREE.Vector3(...config.axis));
    const rotor=new THREE.Group();rotor.name='Official Noctua NF-A4x10 public CAD rotor';frame.add(rotor);this.groups.toolhead.add(frame);
    const material=new THREE.MeshStandardMaterial({color:0x202125,roughness:.78});
    const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(config.rotor.positions,3));
    geometry.setIndex(config.rotor.indices);geometry.computeVertexNormals();
    const impeller=new THREE.Mesh(geometry,material);impeller.name='Noctua manufacturer impeller';rotor.add(impeller);
    this.register({kind:'fan',drive:'hotend',id:'hotend_fan',axis:[0,0,1],sign:1},rotor);
  }
  addHotend(description,probe=false) {
    if(!description)return;
    const materials={metal:this.metal,black:new THREE.MeshStandardMaterial({color:0x080909,metalness:.1,roughness:.4}),dark:new THREE.MeshStandardMaterial({color:0x24272a,metalness:.45,roughness:.35}),ptfe:new THREE.MeshStandardMaterial({color:0xe8e6df,roughness:.65})};
    for(const part of description.parts) {
      let geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(part.positions,3));
      geometry.setIndex(part.indices);geometry.computeVertexNormals();
      let material=materials[part.material];
      if(probe && part.name==='SuperPINDA cable exit') {
        this.probeLedMaterial=new THREE.MeshPhysicalMaterial({color:0x210505,roughness:.23,metalness:0,transmission:.3,thickness:1.2,ior:1.5,
          clearcoat:.85,clearcoatRoughness:.15,emissive:0xff1608,emissiveIntensity:0,
          ...(this.environment?{envMap:this.environment,envMapIntensity:.8}:{})});
        geometry.computeBoundingBox();const bounds=geometry.boundingBox,centre=bounds.getCenter(new THREE.Vector3());
        const height=bounds.max.z-bounds.min.z,base=bounds.min.z;
        geometry.dispose();
        geometry=new THREE.CylinderGeometry(description.cable_radius,description.cable_radius,height,32);
        geometry.rotateX(Math.PI/2);geometry.translate(centre.x,centre.y,centre.z);material=this.black;
        const radius=description.thread_diameter/2,rounding=.2,halfHeight=.55/2;
        const profile=[new THREE.Vector2(0,-halfHeight)];
        for(const side of [-1,1])for(let i=0;i<=6;i++) {
          const angle=(i/6+(side<0?-1:0))*Math.PI/2;
          profile.push(new THREE.Vector2(radius-rounding+rounding*Math.cos(angle),side*(halfHeight-rounding)+rounding*Math.sin(angle)));
        }
        profile.push(new THREE.Vector2(0,halfHeight));
        const resin=new THREE.Mesh(new THREE.LatheGeometry(profile,48),this.probeLedMaterial);
        resin.rotation.x=Math.PI/2;resin.position.set(centre.x,centre.y,base+.2);
        resin.name='SuperPINDA resin LED base';this.groups.toolhead.add(resin);
        centre.z=base+.8;
        this.probeLight=new THREE.PointLight(0xff210d,0,14,2);this.probeLight.name='SuperPINDA detection LED';this.probeLight.position.copy(centre);this.groups.toolhead.add(this.probeLight);
      }
      const mesh=new THREE.Mesh(geometry,material);mesh.name=part.name;this.groups.toolhead.add(mesh);
    }
  }
  addDriveGear() {
    const rotor=new THREE.Group();rotor.position.set(...this.config.extruder_drive_center);rotor.name='Modelled extruder drive hob';
    rotor.add(new THREE.Mesh(new THREE.CylinderGeometry(3.6,3.6,12,32),this.metal));
    const teeth=new THREE.InstancedMesh(new THREE.BoxGeometry(.8,1.8,.7),this.metal,48);
    const matrix=new THREE.Matrix4();
    for(let rim=0;rim<2;rim++)for(let i=0;i<24;i++) {
      const a=i*TAU/24;matrix.makeRotationY(-a);matrix.setPosition(Math.cos(a)*4.25,rim?5:-5,Math.sin(a)*4.25);teeth.setMatrixAt(rim*24+i,matrix);
    }
    rotor.add(teeth);this.groups.toolhead.add(rotor);
    this.register({kind:'rotate',drive:'e',id:'extruder_drive',axis:[0,1,0],sign:1},rotor);
  }
  beltPoint(belt,distance,point,tangent) {
    let d=((distance%belt.length)+belt.length)%belt.length,h,z,dh,dz;
    const {lowCentre:a,highCentre:b,lowRadius:r0,highRadius:r1,topAngle,lowerAngle,straight,highArc,upper,lower}=belt;
    if(d<straight){h=a[0]+r0*Math.cos(topAngle)+upper[0]*d;z=a[1]+r0*Math.sin(topAngle)+upper[1]*d;[dh,dz]=upper;}
    else if((d-=straight)<highArc){const angle=topAngle-d/r1;h=b[0]+r1*Math.cos(angle);z=b[1]+r1*Math.sin(angle);dh=Math.sin(angle);dz=-Math.cos(angle);}
    else if((d-=highArc)<straight){h=b[0]+r1*Math.cos(lowerAngle)+lower[0]*d;z=b[1]+r1*Math.sin(lowerAngle)+lower[1]*d;[dh,dz]=lower;}
    else {d-=straight;const angle=lowerAngle-d/r0;h=a[0]+r0*Math.cos(angle);z=a[1]+r0*Math.sin(angle);dh=Math.sin(angle);dz=-Math.cos(angle);}
    if(belt.drive==='x'){point.set(h,belt.lateral,z);tangent.set(dh,0,dz);}
    else {point.set(belt.lateral,h,z);tangent.set(0,dh,dz);}
  }
  addBelt(description,parent) {
    const motor=this.pulleys.get(description.drive+'_motor'),idler=this.pulleys.get(description.drive+'_idler'),x=description.drive==='x';
    const low=x?motor:idler,high=x?idler:motor,h=x?0:1;
    const belt={...description,lowCentre:[low.pivot[h],low.pivot[2]],highCentre:[high.pivot[h],high.pivot[2]],
      lowRadius:x?32/TAU+.7:6.1+1.225,highRadius:x?6.05+1.225:32/TAU+.7,lateral:idler.pivot[x?1:0],lastPhase:NaN};
    const dx=belt.highCentre[0]-belt.lowCentre[0],dz=belt.highCentre[1]-belt.lowCentre[1],distance=Math.hypot(dx,dz);
    const heading=Math.atan2(dz,dx),alpha=Math.acos((belt.lowRadius-belt.highRadius)/distance);
    belt.topAngle=heading+alpha;belt.lowerAngle=heading-alpha;
    belt.straight=Math.sqrt(distance**2-(belt.lowRadius-belt.highRadius)**2);
    belt.highArc=2*alpha*belt.highRadius;belt.lowArc=(TAU-2*alpha)*belt.lowRadius;
    belt.length=2*belt.straight+belt.highArc+belt.lowArc;
    belt.upper=[Math.sin(belt.topAngle),-Math.cos(belt.topAngle)];belt.lower=[Math.sin(belt.lowerAngle),-Math.cos(belt.lowerAngle)];
    belt.axial=new THREE.Vector3(...description.axis).multiplyScalar(description.drive==='y'?-1:1);
    const positions=[],indices=[],point=new THREE.Vector3(),tangent=new THREE.Vector3(),normal=new THREE.Vector3();
    const distances=[0,belt.straight];
    for(let i=1;i<=96;i++)distances.push(belt.straight+belt.highArc*i/96);
    distances.push(2*belt.straight+belt.highArc);
    for(let i=1;i<=96;i++)distances.push(2*belt.straight+belt.highArc+belt.lowArc*i/96);
    const count=distances.length-1;
    for(let i=0;i<=count;i++) {
      this.beltPoint(belt,distances[i],point,tangent);normal.crossVectors(tangent,belt.axial);
      for(const [width,height] of [[-1,-1],[1,-1],[1,1],[-1,1]]) {
        positions.push(point.x+belt.axial.x*width*description.width/2+normal.x*height*.5,point.y+belt.axial.y*width*description.width/2+normal.y*height*.5,point.z+belt.axial.z*width*description.width/2+normal.z*height*.5);
      }
      if(i<count)for(let j=0;j<4;j++){const a=i*4+j,b=i*4+(j+1)%4;indices.push(a,b,a+4,b,b+4,a+4);}
    }
    const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));geometry.setIndex(indices);geometry.computeVertexNormals();
    const group=new THREE.Group();group.name=description.id+' moving GT2 belt';
    const backing=new THREE.Mesh(geometry,this.black);backing.userData.keepOpaque=true;group.add(backing);
    const tooth=new THREE.Shape();tooth.moveTo(-.45,.375);tooth.lineTo(.45,.375);tooth.lineTo(.4,-.1);
    tooth.quadraticCurveTo(.35,-.375,.1,-.375);tooth.lineTo(-.1,-.375);tooth.quadraticCurveTo(-.35,-.375,-.4,-.1);tooth.closePath();
    const toothGeometry=new THREE.ExtrudeGeometry(tooth,{depth:description.width,bevelEnabled:false,steps:1,curveSegments:4}).rotateX(Math.PI/2).translate(0,description.width/2,0);
    belt.teeth=new THREE.InstancedMesh(toothGeometry,new THREE.MeshStandardMaterial({color:0x25282a,roughness:.86}),Math.round(belt.length/description.pitch));
    belt.teeth.userData.keepOpaque=true;belt.teeth.instanceMatrix.setUsage(THREE.DynamicDrawUsage);belt.teeth.frustumCulled=false;group.add(belt.teeth);parent.add(group);this.belts.push(belt);
  }
  receive(state) {
    this.telemetry=state.connected?state.mechanisms:null;
    const data=this.telemetry;
    if(!data)return;
    if(data.generation!==this.generation){this.generation=data.generation;this.eBase=data.e_mm;this.e=this.eTarget=0;}
    if(Number.isFinite(data.e_mm))this.eTarget=data.e_mm-this.eBase;
  }
  update(pose,nowSeconds) {
    if(this.probeLedMaterial) {
      const data=this.telemetry,age=Date.now()/1000-data?.probe_at;
      this.status.probe=data && (data.probe===0 || data.probe===1) && Number.isFinite(data.probe_at) && age>=0 && age<2.5?data.probe:null;
      const on=this.status.probe===0;
      this.probeLedMaterial.emissiveIntensity=on?2.6:0;
      this.probeLedMaterial.color.setHex(on?0x9c0b04:0x210505);
      this.probeLight.intensity=on?1.2:0;
    }
    const dt=this.lastTime===null?0:Math.max(0,nowSeconds-this.lastTime);this.lastTime=nowSeconds;
    // shortcut: USB reports displacement, not absolute shaft phase; align phase when the viewer opens.
    if(!this.origin)this.origin={...pose};
    this.e+=(this.eTarget-this.e)*(1-Math.exp(-35*dt));
    const steps=this.telemetry?.steps_per_mm||this.config.nominal_steps_per_mm;
    for(const part of this.parts) {
      if(part.kind==='fan') {
        const data=this.telemetry,age=Date.now()/1000-data?.fans_at;
        const measured=data?.fans?.[part.drive+'_rpm'];
        const valid=Number.isFinite(data?.fans_at) && age>=0 && age<4 && Number.isFinite(measured) && measured>=0 && measured<=60000;
        const rpm=valid?measured:0;
        this.status[part.drive+'_rpm']=valid?rpm:null;
        part.phase=(part.phase+rpm/60*TAU*dt*part.sign)%TAU;
        part.node.quaternion.setFromAxisAngle(part.axis,part.phase);
        const sweep=Math.min(TAU,rpm/60*TAU*dt),blur=sweep>.12;
        part.rotor.visible=!blur;part.blur.visible=part.hub.visible=blur;
        if(blur) {
          for(let i=0;i<part.blur.count;i++) {
            this.rotation.setFromAxisAngle(part.axis,-sweep*(i+.5)/part.blur.count*part.sign);
            this.matrix.makeRotationFromQuaternion(this.rotation).multiply(part.sourceMatrix);part.blur.setMatrixAt(i,this.matrix);
          }
          part.blur.instanceMatrix.needsUpdate=true;
        }
      } else {
        const axis=part.drive,index={x:0,y:1,z:2,e:3}[axis];
        const mm=axis==='e'?this.e:pose[axis]-this.origin[axis];
        const angle=part.radius?mm/part.radius:mm*steps[index]/(200*this.config.microsteps[index])*TAU;
        part.phase=(angle*part.sign)%TAU;part.node.quaternion.setFromAxisAngle(part.axis,part.phase);
      }
    }
    for(const belt of this.belts) {
      const phase=(pose[belt.drive]-this.origin[belt.drive])*(belt.drive==='y'?-1:1);
      if(Math.abs(phase-belt.lastPhase)<.005)continue;belt.lastPhase=phase;
      for(let i=0;i<belt.teeth.count;i++) {
        this.beltPoint(belt,i/belt.teeth.count*belt.length+phase,this.point,this.tangent);
        this.normal.crossVectors(this.tangent,belt.axial);this.point.addScaledVector(this.normal,-.85);
        this.matrix.makeBasis(this.tangent,belt.axial,this.normal);this.matrix.setPosition(this.point);belt.teeth.setMatrixAt(i,this.matrix);
      }
      belt.teeth.instanceMatrix.needsUpdate=true;
    }
  }
}



export const printerModel = value => value === 'L' ? 'L' : 'XL';
export const omittedOnL = mesh => mesh.path.includes('SUPPORTS') && !mesh.path.some(name=>name.startsWith('Z TOP REINFORCEMENTS'));

// Both machines share the lower chassis. Only the Z structure loses 200 mm.
export function variantGeometry(mesh, geometry, model) {
  if (model !== 'L') return geometry;
  const path = mesh.path.join('/'), p = geometry.getAttribute('position');
  if(path.includes('LCD (2)') && path.includes('BLACK (1)')) {
    const indices=[];
    for(let i=0;i<geometry.index.count;i+=3) {
      const triangle=[0,1,2].map(k=>geometry.index.getX(i+k));
      if(!triangle.every(v=>p.getY(v)<-475))indices.push(...triangle);
    }
    geometry.setIndex(indices);
  }
  const upperCap=path.includes('Z TOP REINFORCEMENTS');
  if (upperCap || (mesh.mechanism?.drive === 'z' && mesh.mechanism.kind === 'rotate')) {
    const top = upperCap ? -100 : mesh.bounds[5] - 200, axis=upperCap?'y':'z';
    const source = geometry.index ? geometry.toNonIndexed() : geometry;
    const vertices = source.getAttribute('position'), normals = source.getAttribute('normal');
    const positions = [], resultNormals = [];
    const clip=(polygon,axis,bound,sign=1)=>{
      const result=[];
      for(let j=0;j<polygon.length;j++) {
        const a=polygon[j],b=polygon[(j+1)%polygon.length],inside=sign*(a.p[axis]-bound)<=0;
        if(inside)result.push(a);
        if(inside !== (sign*(b.p[axis]-bound)<=0)) {
          const t=(bound-a.p[axis])/(b.p[axis]-a.p[axis]);
          result.push({p:a.p.clone().lerp(b.p,t),n:a.n.clone().lerp(b.n,t).normalize()});
        }
      }
      return result;
    };
    for (let i = 0; i < vertices.count; i += 3) {
      const polygon = [0,1,2].map(k => ({p:new THREE.Vector3().fromBufferAttribute(vertices,i+k),n:new THREE.Vector3().fromBufferAttribute(normals,i+k)}));
      // The L has the flat guide cap, without the XL's hanging side ear or its bolt.
      const pieces=upperCap?[clip(polygon,'y',-142),clip(clip(polygon,'y',-142,-1),'z',256,-1)]:[polygon];
      for(const piece of pieces) {
      const clipped = clip(piece,axis,top);
      for (let j=1;j+1<clipped.length;j++) for (const v of [clipped[0],clipped[j],clipped[j+1]]) {
        positions.push(...v.p.toArray());resultNormals.push(...v.n.toArray());
      }
      }
    }
    if(!upperCap) {
    const [x,y]=mesh.mechanism.pivot, radius=(mesh.bounds[3]-mesh.bounds[0])/2;
    for(let i=0;i<48;i++) for(const v of [[x,y,top],[x+radius*Math.cos(i*Math.PI/24),y+radius*Math.sin(i*Math.PI/24),top],[x+radius*Math.cos((i+1)*Math.PI/24),y+radius*Math.sin((i+1)*Math.PI/24),top]]) {
      positions.push(...v);resultNormals.push(0,0,1);
    }
    }
    if(source!==geometry)source.dispose();geometry.dispose();
    const result=new THREE.BufferGeometry().setAttribute('position',new THREE.Float32BufferAttribute(positions,3)).setAttribute('normal',new THREE.Float32BufferAttribute(resultNormals,3)).setIndex(Array.from({length:positions.length/3},(_,i)=>i));
    if(upperCap)result.translate(0,0,-200);
    return result;
  }
  if(path.includes('ALUMINIUM PROFILES')) {
    for(let i=0;i<p.count;i++)p.setZ(i,p.getZ(i)-200*THREE.MathUtils.clamp((p.getZ(i)+250)/450,0,1));
  } else if(path.includes('Z SMOOTH RODS')) {
    const bottom=mesh.bounds[2],height=mesh.bounds[5]-bottom;
    for(let i=0;i<p.count;i++)p.setZ(i,bottom+(p.getZ(i)-bottom)*(height-200)/height);
  } else if(mesh.bounds[2]>200 && !path.includes('X AXIS')) {
    geometry.translate(0,0,-200);
  }
  return geometry;
}
