export const PATH_TYPES={
 'Perimeter':{label:'Perímetro',color:'#ffe44d'},'External perimeter':{label:'Perímetro externo',color:'#ff863b'},
 'Overhang perimeter':{label:'Perímetro de voladizo',color:'#3356d6'},'Internal infill':{label:'Relleno interno',color:'#c23c37'},
 'Solid infill':{label:'Relleno sólido',color:'#a453b7'},'Top solid infill':{label:'Relleno superior',color:'#ec4949'},
 'Bridge infill':{label:'Puentes',color:'#55b8ad'},'Gap fill':{label:'Relleno de huecos',color:'#dddddd'},
 'Support material':{label:'Soportes',color:'#43b285'},'Support material interface':{label:'Interfaz de soportes',color:'#398ca6'},
 'Skirt/Brim':{label:'Borde / falda',color:'#67c153'},'Custom':{label:'Personalizado',color:'#8fba91'},
 'Travel':{label:'Desplazamientos',color:'#5f9bc7'}};
export function parseGcode(text){
 const groups={},layers=[],stats={};let x=0,y=0,z=0,e=0,feed=1800,relative=false,relativeE=false,width=.45,height=.2,role='Custom',layer=-1,layerZ=null,moveCount=0;
 let density=1.24,diameter=1.75,duration='';
 function segment(a,b,extrusion){
  const distance=Math.hypot(...b.map((v,i)=>v-a[i]));if(distance<.000001)return;
  const type=extrusion>0?role:'Travel';
  if(!groups[type]){groups[type]={values:[],ends:[]};stats[type]={seconds:0,filament:0,length:0};}
  const g=groups[type];g.values.push(...a,...b,extrusion>0?width:.12,extrusion>0?height:.03);g.ends.push(++moveCount);
  stats[type].seconds+=distance/Math.max(feed/60,.01);stats[type].filament+=Math.max(0,extrusion);stats[type].length+=distance;
  if(layer>=0)layers[layer].end=moveCount;
 }
 for(const line of text.split(/\r?\n/)){
  if(line.startsWith(';TYPE:')){const candidate=line.slice(6).trim();role=PATH_TYPES[candidate]?candidate:'Custom';continue;}
  if(line===';LAYER_CHANGE'){layer++;layers[layer]={z:0,start:moveCount+1,end:moveCount};layerZ=null;continue;}
  if(line.startsWith(';Z:')){layerZ=Number(line.slice(3));if(layers[layer])layers[layer].z=layerZ;continue;}
  if(line.startsWith(';HEIGHT:')){const h=Number(line.slice(8));if(h>0)height=h;continue;}
  if(line.startsWith(';WIDTH:')){const w=Number(line.slice(7));if(w>0)width=w;continue;}
  let match=line.match(/^; (filament_density|filament_diameter) = ([\d.]+)/);if(match){if(match[1]==='filament_density')density=Number(match[2]);else diameter=Number(match[2]);continue;}
  match=line.match(/^; estimated printing time \(normal mode\) = (.+)/);if(match){duration=match[1];continue;}
  const code=line.split(';',1)[0].trim();if(!code)continue;
  const tokens=[...code.matchAll(/([A-Z])\s*([-+]?(?:\d*\.\d+|\d+\.?\d*))/gi)];if(!tokens.length)continue;
  const op=tokens[0][1].toUpperCase()+Number(tokens[0][2]),v={};for(const t of tokens.slice(1))v[t[1].toUpperCase()]=Number(t[2]);
  if(op==='G90'){relative=false;continue;}if(op==='G91'){relative=true;continue;}if(op==='M82'){relativeE=false;continue;}if(op==='M83'){relativeE=true;continue;}
  if(op==='G92'){if(v.X!=null)x=v.X;if(v.Y!=null)y=v.Y;if(v.Z!=null)z=v.Z;if(v.E!=null)e=v.E;continue;}
  if(!['G0','G1','G2','G3'].includes(op))continue;
  if(v.F>0)feed=v.F;
  const next=[v.X==null?x:v.X+(relative?x:0),v.Y==null?y:v.Y+(relative?y:0),v.Z==null?z:v.Z+(relative?z:0)];
  const amount=v.E==null?0:relativeE?v.E:v.E-e;
  if(v.E!=null)e=relativeE?e+v.E:v.E;
  if(op==='G2'||op==='G3'){
   if(v.I==null&&v.J==null)throw Error('Esta trayectoria circular no incluye centro I/J. Desactiva los arcos para previsualizarla.');
   const cx=x+(v.I||0),cy=y+(v.J||0),radius=Math.hypot(x-cx,y-cy),start=Math.atan2(y-cy,x-cx);let sweep=Math.atan2(next[1]-cy,next[0]-cx)-start;
   if(op==='G2'&&sweep>=0)sweep-=Math.PI*2;if(op==='G3'&&sweep<=0)sweep+=Math.PI*2;
   const steps=Math.max(2,Math.min(1024,Math.ceil(Math.abs(sweep)*radius)));let previous=[x,y,z];
   for(let i=1;i<=steps;i++){const t=i/steps,end=i===steps?next:[cx+radius*Math.cos(start+sweep*t),cy+radius*Math.sin(start+sweep*t),z+(next[2]-z)*t];segment(previous,end,amount/steps);previous=end;}
  }else segment([x,y,z],next,amount);
  [x,y,z]=next;if(layerZ==null&&layers[layer])layers[layer].z=z;
 }
 for(const [type,g] of Object.entries(groups)){g.values=Float32Array.from(g.values);g.ends=Uint32Array.from(g.ends);stats[type].grams=stats[type].filament*Math.PI*(diameter/2)**2*density/1000;}
 if(!layers.length&&moveCount)layers.push({z,start:1,end:moveCount});
 return {groups,layers:layers.filter(l=>l.end>=l.start),stats,moveCount,duration};
}
