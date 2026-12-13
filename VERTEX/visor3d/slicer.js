import {SlicerEditor,placementError} from './slicer_editor.js';
import {SlicerPaths} from './slicer_paths.js';
const $=id=>document.getElementById(id),host=$('preview');
let catalog=null,job=null,busy=false,exporting=false,drives=[];
const editor=new SlicerEditor(host,()=>{invalidate();error(placementError(editor.objects));enabled();});
const paths=new SlicerPaths(editor);
$('reset-view').onclick=()=>editor.resetView();
function mode(preview){editor.setPreview(preview);paths.group.visible=preview;for(const id of ['path-legend','layer-controls','path-controls'])$(id).hidden=!preview||!paths.data;$('prepare-view').setAttribute('aria-pressed',String(!preview));$('gcode-view').setAttribute('aria-pressed',String(preview));editor.render();}
$('prepare-view').onclick=()=>mode(false);$('gcode-view').onclick=()=>{if(paths.data)mode(true);};
function error(message=''){$('error').textContent=message;}
function invalidate(){job=null;paths.clear();mode(false);$('gcode-view').disabled=true;$('result').hidden=true;error();}
function enabled(){for(const id of ['nozzle','material','quality','supports','model'])$(id).disabled=busy||!catalog?.available;$('slice').disabled=busy||!editor.objects.length||!!placementError(editor.objects)||!catalog?.available;editor.setBusy(busy);$('work').hidden=!busy;$('slice').textContent=busy?'Laminando…':'Laminar pieza';}
function qualityOptions(){const profiles=catalog.profiles.filter(p=>p.nozzle===$('nozzle').value);$('quality').replaceChildren(...profiles.map(p=>new Option(`${Number(p.height).toLocaleString('es-ES',{minimumFractionDigits:2})} mm · ${/DRAFT/.test(p.name)?'Borrador':/SPEED/.test(p.name)?'Rápida':/ULTRADETAIL/.test(p.name)?'Máximo detalle':/DETAIL/.test(p.name)?'Detalle':'Equilibrada'}`,p.id)));const recommended={'0.25':.15,'0.4':.2,'0.6':.3,'0.8':.4}[$('nozzle').value];const choice=profiles.find(p=>Number(p.height)===recommended && /QUALITY/.test(p.name))||profiles.find(p=>Number(p.height)===recommended);if(choice)$('quality').value=choice.id;}
async function loadFiles(files){if(busy)return;try{await editor.addFiles(files);}catch(e){error(e.message);}enabled();}
$('model').onchange=()=>{loadFiles([...$('model').files]);$('model').value='';};
const panel=document.querySelector('.preview-panel');panel.ondragover=e=>{e.preventDefault();if(!busy)panel.classList.add('drag-over');};panel.ondragleave=()=>panel.classList.remove('drag-over');panel.ondrop=e=>{e.preventDefault();panel.classList.remove('drag-over');if(!busy)loadFiles([...e.dataTransfer.files]);};
$('nozzle').onchange=()=>{qualityOptions();invalidate();};for(const id of ['material','quality','supports'])$(id).onchange=invalidate;
async function json(url,options){const response=await fetch(url,options);const data=await response.json();if(!response.ok)throw Error(data.error||'No se pudo completar la operación.');return data;}
$('settings').onsubmit=async event=>{
 event.preventDefault();if(!editor.objects.length||busy)return;let file;try{file=editor.exportSTL();}catch(e){error(e.message);return;}invalidate();busy=true;enabled();
 try{
  const query=new URLSearchParams({filename:editor.objects.length===1?editor.objects[0].userData.name.replace(/\.[^.]+$/,'.stl'):'plataforma.stl',placed:'1',nozzle:$('nozzle').value,material:$('material').value,profile:$('quality').value,supports:$('supports').checked?'1':'0'});
  job=await json('/api/slicer/slice?'+query,{method:'POST',headers:{'Content-Type':'application/octet-stream','X-Vertex-Control':'1'},body:file});
  while(job.status==='slicing'){await new Promise(resolve=>setTimeout(resolve,600));job=await json('/api/slicer/job?id='+job.id);}
  if(job.status!=='ready')throw Error(job.error||'No se pudo laminar la pieza.');
  $('duration').textContent=job.duration||'—';$('filament').textContent=job.filament?Number(job.filament).toLocaleString('es-ES',{maximumFractionDigits:1})+' g':'—';$('download').href='/api/slicer/download?id='+job.id;$('result').hidden=false;$('export-status').textContent='';updateDrives();$('work').querySelector('p').textContent='Preparando la vista por capas…';try{if(await paths.load($('download').href)){$('gcode-view').disabled=false;mode(true);}}catch(e){error(e.message+' El G-code sigue disponible para descargar.');}
 }catch(e){error(e.message);job=null;}finally{busy=false;$('work').querySelector('p').textContent='Laminando con PrusaSlicer…';enabled();}
};
function updateDrives(){const selected=$('drive').value;const options=[new Option(drives.length?'Selecciona una tarjeta':'Sin tarjeta conectada',''),...drives.map(d=>new Option(`${d.root} ${d.label} · ${(d.free/1024**3).toFixed(1)} GB libres`,d.id))];const signature=JSON.stringify(options.map(o=>[o.text,o.value]));if($('drive').dataset.signature!==signature){$('drive').replaceChildren(...options);$('drive').dataset.signature=signature;$('drive').value=drives.some(d=>d.id===selected)?selected:drives.length===1?drives[0].id:'';}$('drive').disabled=!drives.length||exporting;$('export').disabled=!job||job.status!=='ready'||!$('drive').value||exporting;$('drive-hint').textContent=drives.length?'Se guardará en la raíz, sin sobrescribir archivos.':'Conecta una tarjeta SD al ordenador o descarga el G-code.';}
$('drive').onchange=updateDrives;
async function pollDrives(){try{drives=await json('/api/slicer/drives');updateDrives();}catch{drives=[];updateDrives();}setTimeout(pollDrives,2000);}
$('export').onclick=async()=>{if(!job||exporting)return;exporting=true;updateDrives();$('export-status').textContent='Guardando…';try{const result=await json('/api/slicer/export',{method:'POST',headers:{'Content-Type':'application/json','X-Vertex-Control':'1'},body:JSON.stringify({id:job.id,drive:$('drive').value})});$('export-status').textContent=`Guardado: ${result.drive}${result.filename}. Ya puedes expulsar la tarjeta desde Windows.`;}catch(e){$('export-status').textContent=e.message;}finally{exporting=false;updateDrives();}};
try{catalog=await json('/api/slicer/catalog');$('nozzle').replaceChildren(...catalog.nozzles.map(n=>new Option(n.replace('.',',')+' mm',n)));$('nozzle').value='0.4';$('material').replaceChildren(...catalog.materials.map(m=>new Option(m,m)));qualityOptions();if(!catalog.available)error('Instala PrusaSlicer para activar el laminado.');enabled();}catch(e){error(e.message);}pollDrives();
