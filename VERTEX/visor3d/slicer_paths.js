import * as THREE from 'three';
import {PATH_TYPES} from './gcode_parser.js';
export function upperBound(values,value){let low=0,high=values.length;while(low<high){const middle=(low+high)>>>1;if(values[middle]<=value)low=middle+1;else high=middle;}return low;}
function timeLabel(seconds){const minutes=Math.round(seconds/60);return minutes>=60?`${Math.floor(minutes/60)}h ${minutes%60}m`:minutes?minutes+'m':Math.round(seconds)+'s';}
export class SlicerPaths{
 constructor(editor){this.editor=editor;this.group=new THREE.Group();editor.scene.add(this.group);this.data=null;this.materials=[];this.worker=null;this.generation=0;this.min={value:0};this.max={value:Infinity};this.playing=false;
  for(const id of ['layer-bottom','layer-top'])document.getElementById(id).oninput=()=>this.layers(id);
  document.getElementById('path-step').oninput=()=>{this.stop();this.draw(Number(document.getElementById('path-step').value));};
  document.getElementById('path-play').onclick=()=>this.playing?this.stop():this.play();
  document.getElementById('show-travel').onchange=()=>{const travel=this.group.children.find(m=>m.userData.role==='Travel');if(travel)travel.visible=document.getElementById('show-travel').checked;editor.render();};
  document.getElementById('only-layer').onchange=()=>this.layers();
 }
 clear(){this.stop();this.worker?.terminate();this.worker=null;this.generation++;for(const mesh of this.group.children){mesh.geometry.dispose();mesh.material.dispose();mesh.dispose();}this.group.clear();this.data=null;document.getElementById('layer-controls').hidden=true;document.getElementById('path-controls').hidden=true;document.getElementById('path-legend').hidden=true;}
 async load(url){this.clear();const generation=this.generation;const response=await fetch(url);if(!response.ok)throw Error('El G-code ya no está disponible. Vuelve a laminar.');const text=await response.text();if(generation!==this.generation)return false;const worker=new Worker(new URL('./gcode-worker.js',import.meta.url),{type:'module'});this.worker=worker;
  const data=await new Promise((resolve,reject)=>{worker.onmessage=e=>e.data.error?reject(Error(e.data.error)):resolve(e.data.result);worker.onerror=()=>reject(Error('No se pudo previsualizar el G-code.'));worker.postMessage(text);});worker.terminate();if(this.worker===worker)this.worker=null;if(generation!==this.generation)return false;this.data=data;
  const matrix=new THREE.Matrix4(),q=new THREE.Quaternion(),start=new THREE.Vector3(),end=new THREE.Vector3(),direction=new THREE.Vector3(),center=new THREE.Vector3(),scale=new THREE.Vector3(),axis=new THREE.Vector3(1,0,0);
  for(const [role,g] of Object.entries(data.groups)){
   const geometry=new THREE.BoxGeometry(1,1,1);geometry.setAttribute('pathIndex',new THREE.InstancedBufferAttribute(Float32Array.from(g.ends),1));const material=new THREE.MeshStandardMaterial({color:PATH_TYPES[role].color,roughness:.65});
   material.onBeforeCompile=shader=>{shader.uniforms.pathMin=this.min;shader.uniforms.pathMax=this.max;shader.vertexShader='attribute float pathIndex; uniform float pathMin; uniform float pathMax;\n'+shader.vertexShader;shader.vertexShader=shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nif(pathIndex < pathMin || pathIndex > pathMax) transformed *= 0.0;');};material.customProgramCacheKey=()=> 'vertex-path-window';
   const mesh=new THREE.InstancedMesh(geometry,material,g.ends.length);mesh.frustumCulled=false;mesh.userData={role,ends:g.ends};
   for(let i=0;i<g.ends.length;i++){const offset=i*8;start.fromArray(g.values,offset);end.fromArray(g.values,offset+3);direction.subVectors(end,start);const length=direction.length();q.setFromUnitVectors(axis,direction.divideScalar(length));center.addVectors(start,end).multiplyScalar(.5);center.z-=g.values[offset+7]/2;scale.set(length,g.values[offset+6],g.values[offset+7]);matrix.compose(center,q,scale);mesh.setMatrixAt(i,matrix);}mesh.instanceMatrix.needsUpdate=true;mesh.visible=role!=='Travel'||document.getElementById('show-travel').checked;this.group.add(mesh);delete g.values;
  }
  const count=data.layers.length;if(!count)throw Error('El G-code no contiene capas para mostrar.');for(const id of ['layer-bottom','layer-top']){const slider=document.getElementById(id);slider.min=1;slider.max=count;slider.value=id==='layer-top'?count:1;}
  document.getElementById('layer-controls').hidden=false;document.getElementById('path-controls').hidden=false;document.getElementById('path-legend').hidden=false;this.legend();this.layers();return true;
 }
 legend(){const table=document.getElementById('legend-body');table.replaceChildren();const total=Object.entries(this.data.stats).reduce((sum,[role,s])=>sum+(role==='Travel'?0:s.seconds),0);
  for(const [role,stat] of Object.entries(this.data.stats)){if(role==='Travel')continue;const row=document.createElement('tr'),name=document.createElement('td'),label=document.createElement('label'),check=document.createElement('input'),swatch=document.createElement('span');check.type='checkbox';check.checked=true;check.setAttribute('aria-label','Mostrar '+PATH_TYPES[role].label);check.onchange=()=>{this.group.children.find(m=>m.userData.role===role).visible=check.checked;this.editor.render();};swatch.className='type-swatch';swatch.style.background=PATH_TYPES[role].color;label.append(check,swatch,document.createTextNode(PATH_TYPES[role].label));name.append(label);row.append(name);for(const value of ['≈ '+timeLabel(stat.seconds),(100*stat.seconds/Math.max(total,1)).toFixed(1)+'%',stat.grams.toFixed(2)+' g']){const cell=document.createElement('td');cell.textContent=value;row.append(cell);}table.append(row);}
  document.getElementById('legend-total').textContent=this.data.duration||'—';
 }
 layers(changed){if(!this.data)return;this.stop();const low=document.getElementById('layer-bottom'),high=document.getElementById('layer-top');if(Number(low.value)>Number(high.value)){if(changed==='layer-bottom')high.value=low.value;else low.value=high.value;}
  const bottom=document.getElementById('only-layer').checked?Number(high.value)-1:Number(low.value)-1,top=Number(high.value)-1;const first=this.data.layers[bottom],last=this.data.layers[top];this.min.value=first.start;
  const slider=document.getElementById('path-step');slider.min=first.start;slider.max=last.end;slider.value=last.end;
  document.getElementById('layer-top-label').textContent=`${last.z.toFixed(2)} mm · capa ${top+1}`;document.getElementById('layer-bottom-label').textContent=`${first.z.toFixed(2)} mm · capa ${bottom+1}`;this.draw(last.end);
 }
 draw(step){this.max.value=step;for(const mesh of this.group.children)mesh.count=upperBound(mesh.userData.ends,step);document.getElementById('path-position').textContent=`${step.toLocaleString('es-ES')} / ${Number(document.getElementById('path-step').max).toLocaleString('es-ES')}`;this.editor.render();}
 stop(){this.playing=false;cancelAnimationFrame(this.animation);document.getElementById('path-play').textContent='▶';document.getElementById('path-play').setAttribute('aria-label','Reproducir recorrido');}
 play(){if(!this.data)return;const slider=document.getElementById('path-step');if(Number(slider.value)>=Number(slider.max))slider.value=slider.min;this.playing=true;document.getElementById('path-play').textContent='Ⅱ';document.getElementById('path-play').setAttribute('aria-label','Pausar recorrido');let previous=null;let value=Number(slider.value);
  const frame=now=>{if(!this.playing)return;if(previous!=null)value=Math.min(Number(slider.max),value+(now-previous)/1000*Math.max(10,(slider.max-slider.min)/15));previous=now;slider.value=Math.floor(value);this.draw(Math.floor(value));if(value>=Number(slider.max))this.stop();else this.animation=requestAnimationFrame(frame);};this.animation=requestAnimationFrame(frame);
 }
}
