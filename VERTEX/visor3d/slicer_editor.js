import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import {TransformControls} from 'three/addons/controls/TransformControls.js';
import {STLLoader} from 'three/addons/loaders/STLLoader.js';
import {OBJLoader} from 'three/addons/loaders/OBJLoader.js';
import {STLExporter} from 'three/addons/exporters/STLExporter.js';

export function objectBounds(object){object.updateWorldMatrix(true,true);return new THREE.Box3().setFromObject(object);}
export function dropToBed(object){const box=objectBounds(object);object.position.z-=box.min.z;object.updateWorldMatrix(true,true);}
export function arrangeObjects(objects){
 const rows=[];let x=5,y=5,rowHeight=0;
 for(const object of [...objects].sort((a,b)=>objectBounds(b).getSize(new THREE.Vector3()).y-objectBounds(a).getSize(new THREE.Vector3()).y)){
  const box=objectBounds(object),size=box.getSize(new THREE.Vector3());
  if(size.x>290||size.y>290)throw Error('No caben todas las piezas con separación. Reduce el tamaño o elimina alguna.');
  if(x+size.x>295){x=5;y+=rowHeight+6;rowHeight=0;}
  if(y+size.y>295)throw Error('No caben todas las piezas en la plataforma.');
  rows.push({object,delta:new THREE.Vector3(x-box.min.x,y-box.min.y,-box.min.z)});x+=size.x+6;rowHeight=Math.max(rowHeight,size.y);
 }
 for(const row of rows)row.object.position.add(row.delta);
 const total=new THREE.Box3();objects.forEach(o=>total.union(objectBounds(o)));const center=total.getCenter(new THREE.Vector3());
 objects.forEach(o=>{o.position.x+=150-center.x;o.position.y+=150-center.y;o.updateWorldMatrix(true,true);});
}
export function placementError(objects){
 const boxes=objects.map(objectBounds);
 for(const b of boxes)if(b.min.x<-.01||b.min.y<-.01||b.min.z<-.01||b.max.x>300.01||b.max.y>300.01||b.max.z>430.01)return 'Hay piezas fuera de la plataforma. Muévelas o reduce su tamaño.';
 for(let i=0;i<boxes.length;i++)for(let j=0;j<i;j++){
  const a=boxes[i].clone().expandByScalar(-.01),b=boxes[j];if(a.intersectsBox(b))return 'Hay piezas que se solapan. Pulsa Distribuir o sepáralas.';
 }
 return '';
}
const ICONS={add:'M12 3v18M3 12h18',duplicate:'M8 8h13v13H8zM3 16V3h13',remove:'M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14',clear:'M3 6h18M6 6l1 15h10l1-15M9 3h6',center:'M3 12h18M12 3v18M8 8h8v8H8z',arrange:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',copy:'M9 8h12v13H9zM15 8V3H3v13h6',paste:'M8 5H5v16h14V5h-3M8 3h8v4H8z',undo:'M8 4 3 9l5 5M3 9h11a6 6 0 0 1 0 12',redo:'m16 4 5 5-5 5M21 9H10a6 6 0 0 0 0 12',translate:'M12 2v20M2 12h20m-13-7 3-3 3 3m-6 14 3 3 3-3M5 9l-3 3 3 3m14-6 3 3-3 3',scale:'M3 9V3h6M15 21h6v-6M3 3l7 7m4 4 7 7M6 18h5v-5H6z',rotate:'M4 10a8 8 0 1 1 1 8M4 3v7h7',face:'M4 20h16M6 15l10 3 4-11-10-3z',measure:'m3 16 13-13 5 5L8 21zM7 12l3 3m1-7 3 3m1-7 3 3'};
function button(action,label){return `<button type="button" data-edit="${action}" title="${label}" aria-label="${label}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="${ICONS[action]}"/></svg></button>`;}
export class SlicerEditor{
 constructor(host,onChange){
  this.host=host;this.onChange=onChange;this.objects=[];this.assets=new Map();this.past=[];this.future=[];this.clipboard=null;this.selected=null;this.mode='translate';this.preview=false;this.busy=false;this.counter=0;
  this.scene=new THREE.Scene();this.camera=new THREE.PerspectiveCamera(38,1,.1,2500);this.camera.up.set(0,0,1);
  this.renderer=new THREE.WebGLRenderer({antialias:true,alpha:true});this.renderer.setPixelRatio(Math.min(devicePixelRatio,2));this.renderer.domElement.tabIndex=0;host.append(this.renderer.domElement);
  this.controls=new OrbitControls(this.camera,this.renderer.domElement);this.controls.target.set(150,150,0);this.controls.minDistance=15;this.controls.maxDistance=1400;this.controls.addEventListener('change',()=>this.render());
  this.scene.add(new THREE.HemisphereLight(0xffffff,0x54625b,2.5));const light=new THREE.DirectionalLight(0xffffff,2.6);light.position.set(40,-100,500);this.scene.add(light);
  this.models=new THREE.Group();this.scene.add(this.models);this.material=new THREE.MeshStandardMaterial({color:0x54ba18,roughness:.42,metalness:.02});
  const texture=new THREE.TextureLoader().load('/assets/vertex-xl-sheet.svg',()=>this.render());texture.colorSpace=THREE.SRGBColorSpace;texture.anisotropy=Math.min(8,this.renderer.capabilities.getMaxAnisotropy());
  const bed=new THREE.Mesh(new THREE.PlaneGeometry(300,300),new THREE.MeshStandardMaterial({map:texture,roughness:.9,side:THREE.DoubleSide}));bed.position.set(150,150,-.1);this.scene.add(bed);
  new STLLoader().load('/assets/slicer-bed.stl',geometry=>{geometry.computeBoundingBox();const b=geometry.boundingBox;geometry.translate(150-(b.min.x+b.max.x)/2,150-(b.min.y+b.max.y)/2,-b.max.z-.15);const mesh=new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({color:0x303332,roughness:.85}));this.scene.add(mesh);this.render();});
  this.gizmo=new TransformControls(this.camera,this.renderer.domElement);this.gizmo.setSize(.8);this.gizmo.setSpace('world');this.scene.add(this.gizmo.getHelper());
  this.gizmo.addEventListener('dragging-changed',e=>{this.controls.enabled=!e.value;});
  this.gizmo.addEventListener('mouseDown',()=>{this.record();this.dragScale=this.selected.scale.clone();});
  this.gizmo.addEventListener('objectChange',()=>{if(this.selected){if(this.mode==='scale'&&document.getElementById('uniform-scale').checked&&this.dragScale){let ratio=1;for(const k of ['x','y','z'])if(Math.abs(this.selected.scale[k]/this.dragScale[k]-1)>Math.abs(ratio-1))ratio=this.selected.scale[k]/this.dragScale[k];this.selected.scale.copy(this.dragScale).multiplyScalar(Math.max(.001,ratio));}dropToBed(this.selected);this.changed();}});
  this.box=new THREE.Box3Helper(new THREE.Box3(),0xffffff);this.box.material.depthTest=false;this.box.renderOrder=5;this.box.visible=false;this.scene.add(this.box);
  this.ray=new THREE.Raycaster();this.pointer=new THREE.Vector2();this.measurements=new THREE.Group();this.scene.add(this.measurements);this.measurePoints=[];
  this.toolbar=document.getElementById('edit-toolbar');this.toolbar.innerHTML=[['add','Añadir modelos'],['duplicate','Duplicar pieza'],['remove','Eliminar selección'],['clear','Vaciar plataforma'],['center','Centrar selección'],['arrange','Distribuir piezas'],['copy','Copiar pieza'],['paste','Pegar pieza'],['undo','Deshacer'],['redo','Rehacer']].map(a=>button(...a)).join('');
  document.getElementById('transform-tools').innerHTML=[['translate','Mover (M)'],['scale','Escalar (S)'],['rotate','Girar (R)'],['face','Apoyar sobre una cara (F)'],['measure','Medir entre dos puntos']].map(a=>button(...a)).join('');
  document.querySelectorAll('[data-edit]').forEach(b=>b.onclick=()=>this.action(b.dataset.edit));
  this.renderer.domElement.addEventListener('pointerdown',e=>{this.renderer.domElement.focus({preventScroll:true});this.down=[e.clientX,e.clientY];});
  this.renderer.domElement.addEventListener('pointerup',e=>{if(this.preview||this.busy||this.gizmo.dragging||this.gizmo.axis||!this.down||Math.hypot(e.clientX-this.down[0],e.clientY-this.down[1])>4)return;this.pick(e);});
  document.getElementById('object-list').onchange=e=>this.select(this.objects.find(o=>o.userData.id===e.target.value));
  document.getElementById('apply-transform').onclick=()=>this.applyFields();
  host.addEventListener('keydown',e=>{if(e.target!==host&&e.target!==this.renderer.domElement)return;if(e.key==='Delete')this.action('remove');else if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'){e.preventDefault();this.action(e.shiftKey?'redo':'undo');}else if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='c')this.action('copy');else if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='v')this.action('paste');else if(!e.ctrlKey){const mode={m:'translate',s:'scale',r:'rotate',f:'face'}[e.key.toLowerCase()];if(mode)this.action(mode);}});
  new ResizeObserver(()=>{this.renderer.setSize(host.clientWidth,host.clientHeight);this.camera.aspect=host.clientWidth/host.clientHeight;this.camera.updateProjectionMatrix();this.render();}).observe(host);
  this.resetView();this.refresh();
 }
 render(){this.renderer.render(this.scene,this.camera);}
 snapshot(){return this.objects.map(o=>({id:o.userData.id,asset:o.userData.asset,name:o.userData.name,p:o.position.toArray(),q:o.quaternion.toArray(),s:o.scale.toArray()}));}
 record(){this.past.push(this.snapshot());if(this.past.length>32)this.past.shift();this.future=[];}
 restore(snapshot){this.gizmo.detach();this.models.clear();this.objects=[];for(const item of snapshot){const o=this.assets.get(item.asset).clone(true);o.userData={id:item.id,asset:item.asset,name:item.name};o.position.fromArray(item.p);o.quaternion.fromArray(item.q);o.scale.fromArray(item.s);this.models.add(o);this.objects.push(o);}this.select(this.objects.at(-1));this.changed();}
 select(object){this.selected=object||null;this.gizmo.detach();if(object&&!this.preview&&!this.busy&&['translate','scale','rotate'].includes(this.mode)){this.gizmo.attach(object);this.gizmo.setMode(this.mode);this.gizmo.showZ=this.mode!=='translate';}this.refresh();this.render();}
 refresh(){
  const has=!!this.selected,disabled=this.busy||this.preview;
  for(const b of document.querySelectorAll('[data-edit]')){const a=b.dataset.edit;b.disabled=disabled||(!has&&['duplicate','remove','center','copy','translate','scale','rotate','face','measure'].includes(a))||(a==='arrange'&&!this.objects.length)||(a==='clear'&&!this.objects.length)||(a==='paste'&&!this.clipboard)||(a==='undo'&&!this.past.length)||(a==='redo'&&!this.future.length);if(['translate','scale','rotate','face','measure'].includes(a))b.setAttribute('aria-pressed',String(a===this.mode));}
  const list=document.getElementById('object-list');list.replaceChildren(...this.objects.map(o=>new Option(o.userData.name,o.userData.id)));list.value=this.selected?.userData.id||'';list.disabled=disabled||!this.objects.length;
  document.getElementById('object-inspector').hidden=!has||this.preview;
  this.box.visible=has&&!this.preview;if(has){this.box.box.copy(objectBounds(this.selected));const b=this.box.box,size=b.getSize(new THREE.Vector3()),center=b.getCenter(new THREE.Vector3());for(const [prefix,values] of [['pos',center],['rot',this.selected.rotation],['size',size]])for(const axis of ['x','y','z'])document.getElementById(`${prefix}-${axis}`).value=(prefix==='rot'?THREE.MathUtils.radToDeg(values[axis]):values[axis]).toFixed(2);document.getElementById('selection-name').textContent=this.selected.userData.name;}
  document.getElementById('empty').hidden=!!this.objects.length;document.getElementById('model-card').hidden=!this.objects.length;document.getElementById('model-name').textContent=this.objects.length===1?this.objects[0].userData.name:`${this.objects.length} piezas en la plataforma`;document.getElementById('model-size').textContent=has?this.box.box.getSize(new THREE.Vector3()).toArray().map(v=>v.toFixed(1)).join(' × ')+' mm':'';
 }
 changed(){this.select(this.selected);this.onChange();this.render();}
 setBusy(value){this.busy=value;this.select(this.selected);}
 setPreview(value){this.preview=value;this.models.visible=!value;this.measurements.visible=!value;this.select(this.selected);document.getElementById('transform-tools').hidden=value;document.getElementById('edit-toolbar').hidden=value;}
 resetView(fit=false){const bounds=fit&&this.objects.length?new THREE.Box3().setFromObject(this.models):new THREE.Box3(new THREE.Vector3(0,0,0),new THREE.Vector3(300,300,60));const center=bounds.getCenter(new THREE.Vector3()),distance=Math.max(60,bounds.getSize(new THREE.Vector3()).length()*1.65);this.controls.target.copy(center);this.camera.position.copy(center).add(new THREE.Vector3(.65,-1,1.05).normalize().multiplyScalar(distance));this.controls.update();this.render();}
 async addFiles(files){if(this.busy)return;this.record();const errors=[];for(const file of files){try{if(!/\.(stl|obj)$/i.test(file.name)||file.size>80*1024*1024)throw Error('Usa STL u OBJ de hasta 80 MB.');const bytes=await file.arrayBuffer();let content;if(/\.stl$/i.test(file.name)){const geometry=new STLLoader().parse(bytes);geometry.computeVertexNormals();content=new THREE.Mesh(geometry,this.material);}else{content=new OBJLoader().parse(new TextDecoder().decode(bytes));content.traverse(o=>{if(o.isMesh)o.material=this.material;});}const bounds=objectBounds(content),size=bounds.getSize(new THREE.Vector3());if(!size.toArray().every(v=>Number.isFinite(v)&&v>0))throw Error('La pieza no tiene geometría 3D válida.');const root=new THREE.Group();content.position.sub(bounds.getCenter(new THREE.Vector3()));root.add(content);const asset=String(++this.counter);this.assets.set(asset,root);const object=root.clone(true);object.userData={asset,id:String(++this.counter),name:file.name};object.position.set(150,150,0);this.models.add(object);dropToBed(object);this.objects.push(object);this.selected=object;}catch(e){errors.push(file.name+': '+e.message);}}
  try{if(this.objects.length>1)arrangeObjects(this.objects);}catch(e){errors.push(e.message);}this.select(this.selected);this.changed();if(errors.length)throw Error(errors.join('\n'));
 }
 action(action){if(this.busy||this.preview)return;
  if(action==='add'){document.getElementById('model').click();return;}
  if(['translate','scale','rotate','face','measure'].includes(action)){this.mode=action;this.measurePoints=[];this.measurements.clear();document.getElementById('tool-hint').textContent=action==='face'?'Pulsa la cara que quieres apoyar en la cama.':action==='measure'?'Pulsa dos puntos de la pieza para medir.':'';this.select(this.selected);return;}
  if(action==='copy'){this.clipboard=this.selected?this.snapshot().find(o=>o.id===this.selected.userData.id):null;this.refresh();return;}
  if(action==='undo'&&this.past.length){this.future.push(this.snapshot());this.restore(this.past.pop());return;}
  if(action==='redo'&&this.future.length){this.past.push(this.snapshot());this.restore(this.future.pop());return;}
  if(action==='paste'&&!this.clipboard||['duplicate','remove','center'].includes(action)&&!this.selected)return;
  this.record();
  if(action==='duplicate'||action==='paste'){const item=action==='paste'?this.clipboard:this.snapshot().find(o=>o.id===this.selected.userData.id);const o=this.assets.get(item.asset).clone(true);o.userData={id:String(++this.counter),asset:item.asset,name:item.name};o.position.fromArray(item.p);o.quaternion.fromArray(item.q);o.scale.fromArray(item.s);this.models.add(o);this.objects.push(o);this.selected=o;try{arrangeObjects(this.objects);}catch{this.selected.position.x+=10;}}
  if(action==='remove'){this.models.remove(this.selected);this.objects=this.objects.filter(o=>o!==this.selected);this.selected=this.objects.at(-1)||null;}
  if(action==='clear'){this.models.clear();this.objects=[];this.selected=null;}
  if(action==='center'){const center=objectBounds(this.selected).getCenter(new THREE.Vector3());this.selected.position.x+=150-center.x;this.selected.position.y+=150-center.y;dropToBed(this.selected);}
  if(action==='arrange'){try{arrangeObjects(this.objects);}catch(e){document.getElementById('error').textContent=e.message;this.select(this.selected);return;}}
  this.changed();
 }
 applyFields(){if(!this.selected||this.busy||this.preview)return;const values={};for(const prefix of ['pos','rot','size']){values[prefix]={};for(const axis of ['x','y','z']){const v=Number(document.getElementById(`${prefix}-${axis}`).value);if(!Number.isFinite(v)||prefix==='size'&&v<=0){document.getElementById('error').textContent='Introduce dimensiones positivas y valores válidos.';return;}values[prefix][axis]=v;}}
  this.record();const size=objectBounds(this.selected).getSize(new THREE.Vector3()),target=values.size,ratios=new THREE.Vector3(target.x/size.x,target.y/size.y,target.z/size.z);if(document.getElementById('uniform-scale').checked){let ratio=1;for(const k of ['x','y','z'])if(Math.abs(ratios[k]-1)>Math.abs(ratio-1))ratio=ratios[k];ratios.setScalar(ratio);}this.selected.scale.multiply(ratios);this.selected.rotation.set(...['x','y','z'].map(k=>THREE.MathUtils.degToRad(values.rot[k])));const center=objectBounds(this.selected).getCenter(new THREE.Vector3());this.selected.position.x+=values.pos.x-center.x;this.selected.position.y+=values.pos.y-center.y;dropToBed(this.selected);this.changed();
 }
 pick(event){const rect=this.host.getBoundingClientRect();this.pointer.set((event.clientX-rect.left)/rect.width*2-1,-(event.clientY-rect.top)/rect.height*2+1);this.ray.setFromCamera(this.pointer,this.camera);const hit=this.ray.intersectObjects(this.objects,true)[0];if(!hit){this.select(null);return;}let root=hit.object;while(root.parent!==this.models)root=root.parent;
  if(this.mode==='face'){this.record();const normal=hit.face.normal.clone().applyNormalMatrix(new THREE.Matrix3().getNormalMatrix(hit.object.matrixWorld)).normalize();root.quaternion.premultiply(new THREE.Quaternion().setFromUnitVectors(normal,new THREE.Vector3(0,0,-1)));dropToBed(root);this.selected=root;this.changed();return;}
  if(this.mode==='measure'){if(this.measurePoints.length===2){this.measurePoints=[];this.measurements.clear();}this.measurePoints.push(hit.point.clone());const marker=new THREE.Mesh(new THREE.SphereGeometry(.5,12,8),new THREE.MeshBasicMaterial({color:0xffd45e,depthTest:false}));marker.position.copy(hit.point);marker.renderOrder=10;this.measurements.add(marker);if(this.measurePoints.length===2){this.measurements.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(this.measurePoints),new THREE.LineBasicMaterial({color:0xffd45e,depthTest:false})));document.getElementById('tool-hint').textContent='Distancia: '+this.measurePoints[0].distanceTo(this.measurePoints[1]).toFixed(2)+' mm';}this.render();return;}
  this.select(root);
 }
 exportSTL(){const error=placementError(this.objects);if(error)throw Error(error);if(!this.objects.length)throw Error('Añade una pieza.');this.models.updateWorldMatrix(true,true);return new Blob([new STLExporter().parse(this.models,{binary:true})],{type:'application/octet-stream'});}
}
