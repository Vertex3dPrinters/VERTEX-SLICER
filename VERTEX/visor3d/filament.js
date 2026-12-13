import * as THREE from 'three';

export class FilamentView {
  constructor(bed, alignment) {
    this.group=new THREE.Group();bed.add(this.group);
    this.alignment=alignment;
    this.geometry=new THREE.CylinderGeometry(1,1,1,6,1);
    this.material=new THREE.MeshStandardMaterial({color:0xffffff,roughness:.55,polygonOffset:true,polygonOffsetFactor:-4,polygonOffsetUnits:-4});
    this.depositedColor=new THREE.Color(0x169d88);this.activeColor=new THREE.Color(0xffffff);
    this.layerZ=null;this.activeLayer=[];
    this.batches=[];this.cursor=0;this.generation=null;
    this.matrix=new THREE.Matrix4();this.rotation=new THREE.Quaternion();
    this.up=new THREE.Vector3(0,1,0);
  }
  clear() {
    for(const mesh of this.batches){this.group.remove(mesh);mesh.dispose();}
    this.batches=[];this.cursor=0;this.layerZ=null;this.activeLayer=[];
  }
  finishLayer() {
    for(const [mesh,index] of this.activeLayer) {
      mesh.setColorAt(index,this.depositedColor);mesh.instanceColor.needsUpdate=true;
    }
    this.activeLayer=[];this.layerZ=null;
  }
  point(x,y,z) {
    const {inverse:a,offset:b}=this.alignment.machine_to_world;
    const origin=this.alignment.bed_origin_cad;
    x-=b[0];y-=b[1];
    return new THREE.Vector3(origin[0]+a[0][0]*x+a[0][1]*y,
      origin[1]+a[1][0]*x+a[1][1]*y,origin[2]+z);
  }
  append(segment) {
    if(segment.length!==9 || !segment.every(Number.isFinite))throw new Error('Invalid extrusion segment');
    const [,x0,y0,z0,x1,y1,z1,width,height]=segment;
    const a=this.point(x0,y0,z0-height/2),b=this.point(x1,y1,z1-height/2);
    const direction=b.clone().sub(a),length=direction.length();
    if(length<.001)return;
    if(this.layerZ!==null && Math.abs(z1-this.layerZ)>.02)this.finishLayer();
    if(this.layerZ===null)this.layerZ=z1;
    let mesh=this.batches.at(-1);
    if(!mesh || mesh.count===8192) {
      mesh=new THREE.InstancedMesh(this.geometry,this.material,8192);
      mesh.count=0;mesh.frustumCulled=false;
      mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
      this.batches.push(mesh);this.group.add(mesh);
    }
    this.rotation.setFromUnitVectors(this.up,direction.divideScalar(length));
    this.matrix.compose(a.add(b).multiplyScalar(.5),this.rotation,new THREE.Vector3(width/2,length,height/2));
    const index=mesh.count++;
    mesh.setMatrixAt(index,this.matrix);mesh.instanceMatrix.needsUpdate=true;
    mesh.setColorAt(index,this.activeColor);mesh.instanceColor.needsUpdate=true;
    this.activeLayer.push([mesh,index]);
  }
  async update() {
    const response=await fetch('/api/extrusion?after='+this.cursor,{cache:'no-store'});
    if(!response.ok)throw new Error('Extrusion telemetry unavailable');
    const data=await response.json();
    if(this.generation!==data.generation) {
      this.clear();this.generation=data.generation;this.truncated=false;
      return;
    }
    for(const segment of data.segments)this.append(segment);
    if(data.completed && this.cursor===data.cursor && !data.segments.length)this.finishLayer();
    this.cursor=data.cursor;
    const label=document.getElementById('filament-label');
    if(label)label.textContent=(data.partial || this.truncated) && this.cursor?'Filamento · parcial':'Filamento';
  }
}
