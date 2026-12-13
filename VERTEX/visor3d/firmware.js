import {t, translateTree} from './locale.js';
// The page can approve only the single offer selected by the local USB service.
const host=document.createElement('div')
document.querySelector('aside').prepend(host)
const root=host.attachShadow({mode:'open'})
root.innerHTML=`
<style>
:host{display:block;color:#1b2822;font:14px/1.45 system-ui,sans-serif}
*{box-sizing:border-box}[hidden]{display:none!important}
button{color:inherit;border:1px solid #d5dddd;background:#fff;cursor:pointer;border-radius:9px;padding:10px 14px;font:inherit;font-weight:600}
button:disabled{opacity:.55;cursor:default}
#badge{display:flex;width:100%;justify-content:space-between;align-items:center;margin-bottom:12px;padding:9px 12px;text-align:left;background:#f6f8f8;font-size:13px}
#badge.available,.primary{background:#21683f;border-color:#21683f;color:#fff}
dialog{border:none;border-radius:17px;padding:24px;width:min(480px,94vw);max-height:90vh;color:inherit;box-shadow:0 12px 64px #16282030}
dialog::backdrop{background:#101f2366}
h2{font-size:21px;margin:0 0 6px}
#machine{color:#516360;font-size:13px}
#state{font-weight:600;margin:18px 0 10px}
#notes{max-height:22vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;background:#f2f5f4;padding:12px;border-radius:8px;font-size:13px}
label{display:flex;align-items:flex-start;gap:8px;margin:14px 0}
input,progress{accent-color:#21683f}input{width:17px;height:17px;flex-shrink:0}
footer{display:flex;justify-content:flex-end;gap:8px;margin-top:18px;flex-wrap:wrap}
progress{width:100%}#warning{color:#932f14}small{display:block;overflow-wrap:anywhere}
</style>
<button id="badge" type="button"><span id="label">Buscar actualizaciones de firmware</span><span aria-hidden="true">›</span></button>
<dialog aria-labelledby="heading"><h2 id="heading">Firmware VERTEX</h2><div id="machine"></div>
<div role="status" id="state"></div><progress id="steps" max="6" hidden></progress>
<div id="offer" hidden><div id="notes" tabindex="0"></div>
<small id="file"></small>
<label><input id="hardware" type="checkbox">Confirmo que esta impresora tiene placa Einsy y hotend E3D V6. No es Revo.</label>
<label><input id="ready" type="checkbox">Está fría, sin imprimir ni calibrar, con alimentación estable y el USB conectado.</label>
<small>Se actualizarán la aplicación y los idiomas. El bootloader y el identificador USB se conservan.</small></div>
<p role="alert" id="warning"></p>
<footer><button id="close">Cerrar</button><button id="check">Volver a buscar</button><button class="primary" id="apply" disabled hidden>Actualizar firmware</button></footer>
</dialog>`
translateTree(root);
const $=id=>root.getElementById(id), modal=root.querySelector('dialog')
const steps=['pending','download','preflight','writing','languages','reboot']
const messages={
 offline:t('Conecta la VERTEX por USB para consultar su versión.'),checking:t('Buscando versiones estables en GitHub…'),
 current:t('El firmware está al día.'),unsupported:t('No se ha podido confirmar la versión o el hardware compatible.'),
 unavailable:t('No hay una versión estable verificable para este modelo.'),
 unknown_build:t('La versión coincide. No se pudo comprobar el número de compilación.'),
 pending:t('Preparando la actualización…'),download:t('Descargando y verificando el archivo…'),preflight:t('Comprobando identidad, reposo y temperaturas…'),
 writing:t('Escribiendo y verificando el firmware…'),languages:t('Escribiendo y verificando los idiomas…'),reboot:t('Esperando al reinicio y comprobando la versión…'),
 done:t('Actualización completada. Versión verificada por USB.'),error:t('No se pudo completar la comprobación o la actualización.')}
let status={},pending=false,checkQueued=false
function enable(){ $('apply').disabled=pending||!$('hardware').checked||!$('ready').checked||status.phase!=='available' }
function reset(){ $('hardware').checked=$('ready').checked=false;enable() }
function draw(s){
 const changed=s.phase!==status.phase||s.nonce!==status.nonce
 status=s
 const active=steps.includes(s.phase),offer=s.phase==='available'
 if(changed){reset();$('warning').textContent=''}
 $('badge').classList.toggle('available',offer||s.phase==='done')
 $('label').textContent=offer?t('Nuevo firmware · {version} · V6', {version:s.target}):active?t('Actualizando firmware…'):s.phase==='done'?t('Firmware verificado · {version}', {version:s.current}):t('Buscar actualizaciones de firmware')
 $('machine').textContent=s.model?'VERTEX '+s.model+'  ·  '+s.port+'  ·  '+(s.current||t('Versión sin identificar')):''
 $('state').textContent=offer?t('Disponible {version} para E3D V6', {version:s.target}):messages[s.phase]||t('Consulta de firmware')
 $('steps').hidden=!active;$('steps').value=steps.indexOf(s.phase)+1
 $('offer').hidden=$('apply').hidden=!offer
 $('check').hidden=active||['checking','offline','unsupported'].includes(s.phase)
 if(active)$('warning').textContent=t('Mantén la impresora encendida y el USB conectado hasta finalizar.')
 if(s.error)$('warning').textContent=t(s.error)
 if(offer&&changed){
   $('notes').textContent=s.notes.replace(/\[([^\]]+)\]\([^)]+\)/g,'$1').replace(/[*#]+/g,'').trim()||t('Versión estable para tu VERTEX.')
   $('file').textContent=s.name
 }
 enable()
}
async function request(action='',body={}){
 const post=!!action
 if(pending){
  if(action==='/check')checkQueued=true
  return
 }
 pending=true;enable()
 try{
  const res=await fetch('/api/firmware'+action,post?{method:'POST',headers:{'Content-Type':'application/json','X-Vertex-Control':'1'},body:JSON.stringify(body)}:{cache:'no-store'})
  const result=await res.json()
  if(res.ok)draw(result)
  else{$('warning').textContent=t(result.error);reset()}
 }catch{draw({phase:'error',error:t('No responde el visor. Si estabas actualizando, mantén la alimentación y el USB conectados.')})}
 finally{
  pending=false;enable()
  if(checkQueued){checkQueued=false;request('/check')}
 }
}
function open(){
 if(!modal.open){reset();modal.showModal()}
 const current=['available','done','checking',...steps].includes(status.phase)
 request(current?'':'/check')
}
$('badge').onclick=open
window.addEventListener('vertex-firmware',open)
$('close').onclick=()=>modal.close()
$('check').onclick=()=>request('/check')
$('ready').onchange=$('hardware').onchange=enable
$('apply').onclick=()=>{
 if($('apply').disabled)return
 const {model,target,nonce}=status
 if(confirm(t('¿Instalar {version} en VERTEX {model} con Einsy y E3D V6? No desconectes el cable ni apagues la impresora.', {version:target, model})))
    request('/install',{nonce,model,target,hardware:'EINSY_E3D_V6',idle:true})
}
if(new URLSearchParams(location.search).has('firmware'))open()
async function poll(){await request();setTimeout(poll,modal.open?950:6000)}
poll()
