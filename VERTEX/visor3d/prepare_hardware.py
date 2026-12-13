"""Generate mounted chrome hardware and the missing bed-MOSFET assembly for the viewer."""
import json,math,array
from pathlib import Path
from collections import defaultdict,Counter
from hardware_threads import thread_mesh,PITCH
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder,BRepPrimAPI_MakeCone,BRepPrimAPI_MakePrism,BRepPrimAPI_MakeBox
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace,BRepBuilderAPI_MakeEdge,BRepBuilderAPI_MakeWire
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut,BRepAlgoAPI_Fuse
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BRep import BRep_Tool
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED
from OCP.TopoDS import TopoDS
from OCP.TopLoc import TopLoc_Location
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.GC import GC_MakeArcOfCircle
from OCP.gp import gp_Pnt,gp_Dir,gp_Ax2,gp_Vec
ROOT=Path(__file__).resolve().parent
meta=json.loads((ROOT/'assets/model.json').read_text(encoding='utf-8'));plan=json.loads((ROOT/'manual/hardware-placement.json').read_text())
base=meta.get('hardware_base_bytes',meta['bytes']);binary=bytearray((ROOT/'assets/model.bin').read_bytes()[:base]);meta['meshes']=[m for m in meta['meshes'] if not m.get('assembly_detail')]
Z=gp_Dir(0,0,1)
def cylinder(r,h,z=0):return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(0,0,z),Z),r,h).Shape()
def polygon(radius,sides,z):
 p=BRepBuilderAPI_MakePolygon()
 for i in range(sides):p.Add(gp_Pnt(radius*math.cos(i*math.tau/sides),radius*math.sin(i*math.tau/sides),z))
 p.Close();return p.Wire()
def prism(radius,sides,h,z=0):return BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(polygon(radius,sides,z)).Face(),gp_Vec(0,0,h)).Shape()
def cut(a,b):return BRepAlgoAPI_Cut(a,b).Shape()
def fuse(a,b):return BRepAlgoAPI_Fuse(a,b).Shape()
def shape_for(kind,d,length):
 if kind=='pin':return cylinder(d/2,length,-length)
 if kind=='socket_screw':
  head=cut(cylinder(d*.85,d),prism(d*.83/math.sqrt(3),6,d, d*.4));return head
 if kind=='countersunk_screw':
  head=BRepPrimAPI_MakeCone(gp_Ax2(gp_Pnt(0,0,-d*.55),Z),d/2,d*1.05,d*.55).Shape()
  return cut(head,prism(d*.63/math.sqrt(3),6,d,-d*.4))
 if kind in ('hex','nyloc'):
  af={2:4,3:5.5,4:7,12:19}[d];h=d*1.3 if kind=='nyloc' else length
  return cut(prism(af/math.sqrt(3),6,h),cylinder(d*.5+.03*PITCH[d],h+2,-1))
 if kind=='square':return cut(BRepPrimAPI_MakeBox(gp_Pnt(-2.75,-2.75,0),5.5,5.5,1.8).Shape(),cylinder(d/2+.03*PITCH[d],4,-1))
 if kind=='tnut':
  assert d==4
  # Opposed rounded cam corners allow insertion through a 6 mm profile slot and quarter-turn locking.
  a,b,c,e,f,g=[gp_Pnt(*v) for v in [(-5.25,-1.2,0),(-3.45,-3,0),(5.25,-3,0),(5.25,1.2,0),(3.45,3,0),(-5.25,3,0)]]
  wire=BRepBuilderAPI_MakeWire()
  for first,last in [(b,c),(c,e)]:wire.Add(BRepBuilderAPI_MakeEdge(first,last).Edge())
  wire.Add(BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(e,gp_Pnt(4.7228,2.4728,0),f).Value()).Edge())
  for first,last in [(f,g),(g,a)]:wire.Add(BRepBuilderAPI_MakeEdge(first,last).Edge())
  wire.Add(BRepBuilderAPI_MakeEdge(GC_MakeArcOfCircle(a,gp_Pnt(-4.7228,-2.4728,0),b).Value()).Edge())
  assert wire.IsDone() and wire.Wire().Closed(),'Hammer nut cam outline must be closed'
  body=BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(wire.Wire()).Face(),gp_Vec(0,0,4)).Shape()
  for x in [-4,-2,2,4]:
   triangle=BRepBuilderAPI_MakePolygon()
   for point in [(x-.22,-3.2,-.01),(x+.22,-3.2,-.01),(x,-3.2,.3)]:triangle.Add(gp_Pnt(*point))
   triangle.Close();groove=BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(triangle.Wire()).Face(),gp_Vec(0,6.4,0)).Shape();body=cut(body,groove)
  result=cut(body,cylinder(d/2+.03*PITCH[d],6,-1))
  assert BRepCheck_Analyzer(result).IsValid(),'Invalid hammer nut solid'
  return result
 if kind=='washer':return cut(cylinder(3.5 if d==3 else 5,length),cylinder(d*.55,length+2,-1))
 raise ValueError(kind)
def tessellate(shape):
 BRepMesh_IncrementalMesh(shape,.12,False,.22,False);p=[];idx=[];faces=TopExp_Explorer(shape,TopAbs_FACE)
 while faces.More():
  face=TopoDS.Face(faces.Current());faces.Next();loc=TopLoc_Location();tri=BRep_Tool.Triangulation_s(face,loc)
  if tri is None:continue
  offset=len(p)//3
  for i in range(1,tri.NbNodes()+1):
   v=tri.Node(i).Transformed(loc.Transformation());p.extend([v.X(),v.Y(),v.Z()])
  for i in range(1,tri.NbTriangles()+1):
   a,b,c=tri.Triangle(i).Get()
   if face.Orientation()==TopAbs_REVERSED:b,c=c,b
   idx.extend([offset+a-1,offset+b-1,offset+c-1])
 return p,idx
def geometry_for(kind,d,length):
 p,idx=tessellate(shape_for(kind,d,length))
 if kind in ('socket_screw','countersunk_screw','hex','nyloc','square','tnut'):
  internal=kind in ('hex','nyloc','square','tnut')
  height=4 if kind=='tnut' else 1.8 if kind=='square' else d*1.3 if kind=='nyloc' else length
  head_depth=d*.55 if kind=='countersunk_screw' else 0
  tp,ti=thread_mesh(d,height-head_depth,internal)
  for k in range(2,len(tp),3):tp[k]-=head_depth
  offset=len(p)//3;p.extend(tp);idx.extend(offset+i for i in ti)
 return p,idx
cache={};batches={}
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def normal(v):
 l=math.sqrt(dot(v,v));return [x/l for x in v]
def append_geometry(positions,indices,item,color):
 path=item['path'];screw=item['kind'] in ('socket_screw','countersunk_screw','terminal screw')
 hardware=item['kind'] in ('socket_screw','countersunk_screw','pin','hex','nyloc','square','tnut','washer','spring','terminal screw')
 family='usb' if item['kind'].startswith('USB type B') else 'hardware' if hardware else 'electronics'
 key=(tuple(path),tuple(color),screw,family);batch=batches.setdefault(key,dict(path=path,color=color,screws=screw,positions=[],indices=[],items=[]));offset=len(batch['positions'])//3
 batch['positions'].extend(positions);batch['indices'].extend(offset+i for i in indices);batch['items'].append(item)
def mount(local,item,color=(.62,.64,.66)):
 if item.get('finish')=='black':color=(.012,.012,.012)
 p,idx=local;z=item['out']
 slot=item['slot_axis'] if item['kind']=='tnut' else ([0,1,0] if abs(z[1])<.9 else [1,0,0])
 x=normal(cross(slot,z));y=cross(z,x);head=item['head'];world=[]
 for i in range(0,len(p),3):world.extend(head[k]+x[k]*p[i]+y[k]*p[i+1]+z[k]*p[i+2] for k in range(3))
 append_geometry(world,idx,item,color)
for item in plan['items']:
 kind=item['kind'];d=item['diameter'];length=item['length'];key=(kind,d,length)
 if kind=='washer' and d==5:
  positions=[];indices=[];steps=80
  for i in range(steps+1):
   angle=i/steps*(math.tau-.22);rise=i/steps*.65
   for r,z in [(2.75,0),(5,0),(5,length),(2.75,length)]:positions.extend([r*math.cos(angle),r*math.sin(angle),z+rise])
   if i<steps:
    for j in range(4):
     a=i*4+j;b=i*4+(j+1)%4;indices.extend([a,b,a+4,b,b+4,a+4])
  indices.extend([0,2,1,0,3,2,steps*4,steps*4+1,steps*4+2,steps*4,steps*4+2,steps*4+3])
  mount((positions,indices),item);continue
 if kind=='spring':
  positions=[];indices=[];steps=160;sides=8
  for i in range(steps+1):
   a=i/steps*8*math.tau;centre=[3*math.cos(a),3*math.sin(a),-i/steps*length];t=normal([-3*math.sin(a),3*math.cos(a),-length/(8*math.tau)]);n=[math.cos(a),math.sin(a),0];b=cross(t,n)
   for j in range(sides):
    angle=j/sides*math.tau;positions.extend(centre[k]+.35*(n[k]*math.cos(angle)+b[k]*math.sin(angle)) for k in range(3))
    if i<steps:
     q=i*sides+j;r=i*sides+(j+1)%sides;indices.extend([q,r,q+sides,r,r+sides,q+sides])
  mount((positions,indices),item);continue
 if key not in cache:cache[key]=geometry_for(*key)
 mount(cache[key],item)
# Rectangular neodymium magnets centred in the actual rounded pockets of the current heatbed.
bores=json.loads((ROOT/'manual/cad-bores.json').read_text());ends=[];pocket_ceiling=[]
for bore in bores:
 if 'VERTEX XL HEATBED' not in bore['path'] or abs(bore['radius']-3.252285)>.001:continue
 point=bore['start'][:2]
 if all(math.dist(point,p)>.01 for p in ends):ends.append(point)
 pocket_ceiling.append(max(bore['start'][2],bore['end'][2]))
pairs=[(i,j) for i in range(len(ends)) for j in range(i+1,len(ends)) if abs(math.dist(ends[i],ends[j])-20.2324335)<.01]
assert len(pairs)==52 and all(sum(i in pair for pair in pairs)==1 for i in range(len(ends))),'Ambiguous heatbed magnet pockets'
magnet_path=next(m['path'] for m in meta['meshes'] if 'VERTEX XL HEATBED' in m['path'])
magnet_geometry=tessellate(BRepPrimAPI_MakeBox(gp_Pnt(-10,-3,-1.5),20,6,3).Shape())
meta['bed_magnets']=[]
for i,j in pairs:
 a,b=ends[i],ends[j];angle=math.atan2(b[1]-a[1],b[0]-a[0]);c,s=math.cos(angle),math.sin(angle)
 centre=[(a[0]+b[0])/2,(a[1]+b[1])/2,max(pocket_ceiling)-1.5];positions=[]
 p,idx=magnet_geometry
 for k in range(0,len(p),3):positions.extend([centre[0]+c*p[k]-s*p[k+1],centre[1]+s*p[k]+c*p[k+1],centre[2]+p[k+2]])
 item=dict(kind='Neodymium magnet 20x6x3',path=magnet_path,manual_pdf_page=54,evidence='Owner dimensions; current CAD rounded pocket centres and ceiling')
 append_geometry(positions,idx,item,(.62,.64,.66))
 meta['bed_magnets'].append(dict(centre=centre,rotation_z=angle,size=[20,6,3],pocket_ends=[a,b]))
# The MOSFET mount positions exist in the CAD; its populated PCB is reconstructed from manual pages 120-121.
box_path=next(m['path'] for m in meta['meshes'] if 'RAMBO BOX (1)' in m['path'])
def box(name,position,size,color):
 shape=BRepPrimAPI_MakeBox(gp_Pnt(*position),*size).Shape();p,i=tessellate(shape)
 item=dict(kind=name,path=box_path,manual_pdf_page=121,evidence='Visual reconstruction from manual photograph and CAD mount spacing')
 append_geometry(p,i,item,color)
pcb=BRepPrimAPI_MakeBox(gp_Pnt(-205.5,-12.78,-187.7),40,1.6,49).Shape()
for x,z in [(-202.52,-184.73),(-202.52,-141.73),(-168.52,-184.73)]:
 pcb=cut(pcb,BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x,-13,z),gp_Dir(0,1,0)),1.7,3).Shape())
append_geometry(*tessellate(pcb),dict(kind='MOSFET PCB',path=box_path,manual_pdf_page=121),(.015,.23,.07))
box('MOSFET heat sink base',[-196,-22.78,-172],[20,10,22],(.012,.012,.012))
for i in range(8):box('MOSFET heat sink fin',[-196+i*2.6,-28.78,-172],[1,6,22],(.012,.012,.012))
for x in [-202,-180]:
 box('MOSFET power terminal', [x,-24.78,-184],[14,12,8],(.025,.28,.07))
 for dx in [3.5,10.5]:
  item=dict(kind='terminal screw',path=box_path,manual_pdf_page=121,head=[x+dx,-24.78,-180],out=[0,-1,0])
  mount(geometry_for('socket_screw',3,4),item)
box('MOSFET signal connector',[-196,-19.78,-145],[8,7,5],(.8,.8,.72))
# USB type B replaces the solid rectangular placeholder in the imported Einsy CAD.
usb_bounds=[-179.9165955,-58.4864388,-41.3807678,-170.3165894,-46.4142113,-25.3633652]
cx=(usb_bounds[0]+usb_bounds[3])/2;cy=(usb_bounds[1]+usb_bounds[4])/2;front=usb_bounds[5];back=usb_bounds[2]
def usb_profile(inset,z):
 w=6.03611375-inset;h=4.80000305-inset;chamfer=2-inset*.4;p=BRepBuilderAPI_MakePolygon()
 for u,v in [(-w,-h),(w,-h),(w,h-chamfer),(w-chamfer,h),(-w+chamfer,h),(-w,h-chamfer)]:p.Add(gp_Pnt(cx+v,cy+u,z))
 p.Close();return BRepBuilderAPI_MakeFace(p.Wire()).Face()
shell=BRepPrimAPI_MakePrism(usb_profile(0,back),gp_Vec(0,0,front-back)).Shape()
cavity=BRepPrimAPI_MakePrism(usb_profile(.65,back+1),gp_Vec(0,0,front-back+1)).Shape()
shell=cut(shell,cavity)
assert BRepCheck_Analyzer(shell).IsValid(),'USB shield must be a valid hollow solid'
usb_item=dict(kind='USB type B shield',path=box_path,manual_pdf_page=120,evidence='Owner identifies USB port; dimensions and orientation from original Einsy connector bounds')
append_geometry(*tessellate(shell),usb_item,(.62,.64,.66))
box('USB type B dark socket',[cx-4.1,cy-5.35,back+.9],[8.2,10.7,.4],(.012,.013,.014))
box('USB type B insulating insert',[cx-2.3,cy-2.7,front-9],[4.6,5.4,5],(.8,.79,.73))
for dx in (-1.35,1.35):
 for dy in (-1.65,1.65):box('USB type B gold contact',[cx+dx-.35,cy+dy-.55,front-4.1],[.7,1.1,1.5],(.67,.43,.085))
meta['usb_connector']=dict(type='USB Type B',source_bounds=usb_bounds,opening_z=front,contacts=4,wall_thickness=.65)
# Cable paths hidden in the manual photographs are visual routes, not electrical schematics.
def cable(name,points,radius,color,path,page,width=None):
 positions=[];indices=[];steps=72;sides=4 if width else 8;previous_normal=[1,0,0]
 for i in range(steps+1):
  t=i/steps;u=1-t
  c=[u**3*points[0][k]+3*u*u*t*points[1][k]+3*u*t*t*points[2][k]+t**3*points[3][k] for k in range(3)]
  tangent=normal([3*u*u*(points[1][k]-points[0][k])+6*u*t*(points[2][k]-points[1][k])+3*t*t*(points[3][k]-points[2][k]) for k in range(3)])
  n=normal([previous_normal[k]-tangent[k]*dot(previous_normal,tangent) for k in range(3)]);previous_normal=n;b=cross(tangent,n)
  profile=[(-width/2,-radius),(width/2,-radius),(width/2,radius),(-width/2,radius)] if width else [(radius*math.cos(j*math.tau/sides),radius*math.sin(j*math.tau/sides)) for j in range(sides)]
  for j,(x,y) in enumerate(profile):
   positions.extend(c[k]+n[k]*x+b[k]*y for k in range(3))
   if i<steps:
    a=i*sides+j;q=i*sides+(j+1)%sides;indices.extend([a,q,a+sides,q,q+sides,a+sides])
 append_geometry(positions,indices,dict(kind=name,path=path,manual_pdf_page=page,evidence='Visual cable route from assembly photographs; not an electrical wiring diagram'),color)
for shift in [-2,2]:
 color=(.5,.015,.01) if shift>0 else (.012,.012,.012)
 cable('MOSFET power cable',[[-198+shift,-24.78,-180],[-195+shift,-40,-166],[-186+shift,-30,-136],[-181+shift,-28,-119]],.9,color,box_path,121)
 cable('MOSFET bed cable',[[-176+shift,-24.78,-180],[-172+shift,-35,-163],[-187+shift,-10,-136],[-184+shift,7,-117]],.9,color,box_path,121)
 cable('MOSFET control pair',[[-192+shift/3,-19.78,-142.5],[-190+shift/3,-36,-139],[-181+shift/3,-35,-130],[-180+shift/3,-27,-119]],.4,color,box_path,121)
def store(values,code):
 offset=len(binary);binary.extend(array.array(code,values).tobytes());return dict(offset=offset,count=len(values))
for batch in batches.values():
 p=batch['positions'];idx=batch['indices'];assert all(math.isfinite(v) for v in p);assert all(0<=i<len(p)//3 for i in idx)
 name='Assembly hardware' if all(i['kind'] in ['socket_screw','countersunk_screw','pin','hex','nyloc','square','tnut','washer','spring','terminal screw'] for i in batch['items']) else 'Assembly electronics and cables'
 if all(i['kind']=='Neodymium magnet 20x6x3' for i in batch['items']):name='Heatbed neodymium magnets'
 if all(i['kind'].startswith('USB type B') for i in batch['items']):name='USB Type B socket'
 meta['meshes'].append(dict(name=name,path=batch['path'][:-2]+[name],color=batch['color'],position=store(p,'f'),normal=None,index=store(idx,'I'),
  bounds=[min(p[k::3]) for k in range(3)]+[max(p[k::3]) for k in range(3)],assembly_detail=True,hardware=name=='Assembly hardware',hardware_finish='black' if any(i.get('finish')=='black' for i in batch['items']) else 'chrome',
  threaded_count=sum(i['kind'] in ['socket_screw','countersunk_screw','hex','nyloc','square','tnut','terminal screw'] for i in batch['items']),
  hardware_screws=batch['screws'],manual_pdf_pages=sorted({i['manual_pdf_page'] for i in batch['items']}),instance_count=len(batch['items'])))
meta['bytes']=len(binary);meta['hardware_base_bytes']=base;meta['hardware_inventory']=dict(source=plan['source_repository'],revision=plan['source_revision'],count=len(plan['items']),kinds=dict(Counter(i['kind'] for i in plan['items'])),notes=plan['notes'])
(ROOT/'assets/model.bin.tmp').write_bytes(binary);(ROOT/'assets/model.json.tmp').write_text(json.dumps(meta),encoding='utf-8')
(ROOT/'assets/model.bin.tmp').replace(ROOT/'assets/model.bin');(ROOT/'assets/model.json.tmp').replace(ROOT/'assets/model.json')
print({'hardware':len(plan['items']),'batches':len(batches),'mesh_count':len(meta['meshes']),'bytes':len(binary)})


