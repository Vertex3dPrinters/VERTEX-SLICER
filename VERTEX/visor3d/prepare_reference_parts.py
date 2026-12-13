"""Official Noctua impeller and V6 reconstruction from E3D's dimensioned drawings."""
import json,math,hashlib
from pathlib import Path
from OCP.STEPControl import STEPControl_Reader
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_SOLID,TopAbs_FACE,TopAbs_REVERSED
from OCP.TopoDS import TopoDS
from OCP.BRep import BRep_Tool
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.TopLoc import TopLoc_Location
from OCP.BRepPrimAPI import BRepPrimAPI_MakeCylinder,BRepPrimAPI_MakeBox,BRepPrimAPI_MakeRevol,BRepPrimAPI_MakeSphere,BRepPrimAPI_MakePrism
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon,BRepBuilderAPI_MakeFace
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut,BRepAlgoAPI_Common,BRepAlgoAPI_Fuse
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.gp import gp_Pnt,gp_Ax1,gp_Ax2,gp_Dir,gp_Vec
from hardware_threads import thread_mesh,PITCH

ROOT=Path(__file__).resolve().parent
REF=ROOT/'assets/reference-parts'
meta=json.loads((ROOT/'assets/model.json').read_text())
alignment=json.loads((ROOT/'assets/alignment.json').read_text())

def tessellate(shape,transform=lambda x,y,z:(x,y,z)):
 BRepMesh_IncrementalMesh(shape,.04,False,.12,False)
 p=[];idx=[];faces=TopExp_Explorer(shape,TopAbs_FACE)
 while faces.More():
  face=TopoDS.Face(faces.Current());faces.Next();loc=TopLoc_Location();tri=BRep_Tool.Triangulation_s(face,loc)
  if tri is None:continue
  offset=len(p)//3
  for i in range(1,tri.NbNodes()+1):
   v=tri.Node(i).Transformed(loc.Transformation());p.extend(round(a,5) for a in transform(v.X(),v.Y(),v.Z()))
  for i in range(1,tri.NbTriangles()+1):
   a,b,c=tri.Triangle(i).Get()
   if face.Orientation()==TopAbs_REVERSED:b,c=c,b
   idx.extend([offset+a-1,offset+b-1,offset+c-1])
 assert p and all(math.isfinite(x) for x in p)
 return dict(positions=p,indices=idx)

step=REF/'NF-A4x10_public-CAD.stp'
reader=STEPControl_Reader();reader.ReadFile(str(step));reader.TransferRoots()
solids=[];explorer=TopExp_Explorer(reader.OneShape(),TopAbs_SOLID)
while explorer.More():solids.append(explorer.Current());explorer.Next()
assert len(solids)==11,'Review official STEP solid layout before selecting its impeller'
# Source rotor axis is Y; this reflection preserves winding (determinant +1).
rotor=tessellate(solids[1],lambda x,y,z:(x,z,5-y))
rotor.update(source='https://cdn.noctua.at/media/46800471/NF-A4x10_Public-CAD.zip?download=true',sha256=hashlib.sha256(step.read_bytes()).hexdigest(),solid_index=1,
 notice='Official public visualization CAD. Impeller geometry modified by Noctua; see reference-parts/README.txt. Not a manufacturing or aerodynamic model.')
meta['mechanisms']['noctua']['rotor']=rotor
meta['mechanisms']['noctua']['rotor_center']=[-178.51,-175.74,51.5]

def cylinder(radius,length,point=(0,0,0),axis=(0,0,1)):
 return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(*point),gp_Dir(*axis)),radius,length).Shape()

def cut(shape,tool):return BRepAlgoAPI_Cut(shape,tool).Shape()

def lathe(profile):
 polygon=BRepBuilderAPI_MakePolygon()
 for r,z in profile:polygon.Add(gp_Pnt(r,0,z))
 polygon.Close()
 return BRepPrimAPI_MakeRevol(BRepBuilderAPI_MakeFace(polygon.Wire()).Face(),gp_Ax1(gp_Pnt(0,0,0),gp_Dir(0,0,1))).Shape()

tip=alignment['nozzle_tip_cad'];parts=[]
def add(name,shape,color='metal',hotside=False):
 assert BRepCheck_Analyzer(shape).IsValid(),name
 mesh=tessellate(shape,lambda x,y,z:(tip[0]+(y if hotside else x),tip[1]+(-x if hotside else y),tip[2]+z));mesh.update(name=name,material=color);parts.append(mesh)

# V6-175-SINK, edition 6: 42.7 mm, eleven 1 mm fins on a 2.5 mm pitch.
outer=[(6,0),(11.15,0)]
for i in range(11):
 z=i*2.5
 if i:outer.extend([(6,z),(11.15,z)])
 outer.extend([(11.15,z+1),(6,z+1)])
outer.extend([(6,27.5),(8,27.5),(8,28.5),(6,28.5),(6,30),(8,30),(8,33),(6,33),(6,39),(8,39),(8,42.7)])
outer.extend([(4,42.7),(4,36.2),(2.1,36.2),(2.1,15.1),(3.5,15.1),(3.5,0)])
sink=17.9
add('E3D V6 heatsink – 11 fins, 42.7 mm',lathe([(r,z+sink) for r,z in outer]))
# V6-175-BREAK: 5 mm M6 side, 2.1 mm neck, 15 mm cold side.
add('E3D V6 stainless heatbreak',lathe([(3,10.5),(3,15.5),(1.5,15.5),(1.5,17.6),(3.5,17.6),(3.5,28.6),(2.5,28.6),(2.5,32.6),(2.05,32.6),(2.05,17.6),(1,17.6),(1,10.5)]))
# V6-BLOCK-CARTRIDGE-ALU, rev 8.1: 23 x 16 x 11.5 mm; nozzle 8 mm from the short edge.
block=BRepPrimAPI_MakeBox(gp_Pnt(-15,-8,4),23,16,11.5).Shape()
for tool in [cylinder(3,13,(0,0,3)),cylinder(3,18,(-6.5,-9,8)),cylinder(1.55,18,(6,-9,9.75)),cylinder(1.5,13,(-12.5,0,3)),cylinder(1.5,13,(6,0,3)),BRepPrimAPI_MakeBox(gp_Pnt(-16,-9,6.7),9.5,18,1).Shape()]:block=cut(block,tool)
add('E3D V6 cartridge heater block – 23 x 16 x 11.5 mm',block,hotside=True)
add('E3D V6 heater cartridge – diameter 6 mm',cylinder(2.95,20,(-6.5,-10,8),(0,1,0)),hotside=True)
add('E3D V6 thermistor cartridge – diameter 3 mm',cylinder(1.48,15,(6,-8,9.75),(0,1,0)),hotside=True)
# M3 button head: spherical cap, 5.7 mm diameter, 1.65 mm high, 2 mm hex socket.
r=(2.85**2+1.65**2)/(2*1.65)
cap=BRepAlgoAPI_Common(BRepPrimAPI_MakeSphere(gp_Pnt(-12.5,0,2.35+r),r).Shape(),BRepPrimAPI_MakeBox(gp_Pnt(-16,-3.5,2.35),7,7,1.65).Shape()).Shape()
screw=BRepAlgoAPI_Fuse(cap,cylinder(1.5,10,(-12.5,0,4))).Shape()
hexagon=BRepBuilderAPI_MakePolygon()
for i in range(6):
 a=i*math.tau/6;hexagon.Add(gp_Pnt(-12.5+2/math.sqrt(3)*math.cos(a),2/math.sqrt(3)*math.sin(a),1.5))
hexagon.Close();screw=cut(screw,BRepPrimAPI_MakePrism(BRepBuilderAPI_MakeFace(hexagon.Wire()).Face(),gp_Vec(0,0,1.9)).Shape())
add('E3D V6 rear M3 button-head clamp screw',screw,'black',hotside=True)
add('E3D V6 thermistor grub screw',cylinder(1.5,2,(6,0,13.5)),'dark',hotside=True)
add('E3D V6 PTFE liner',lathe([(2,32.6),(2,62.3),(.9,62.3),(.9,32.6)]),'ptfe')
add('E3D V6 embedded collet',lathe([(3,60.6),(3,61.2),(4.5,61.2),(4.5,62.3),(2,62.3),(2,60.6)]),'dark')
meta['reference_hotend']=dict(parts=parts,source='https://www.dhm-online.com/index.php?controller=attachment&id_attachment=55',manufacturer='E3D-Online Ltd',
 drawings=['V6-175-SINK edition 6','V6-175-BREAK edition 1','V6-BLOCK-CARTRIDGE-ALU revision 8.1'],license='GPL-3.0-or-later',
 basis='Dimensioned E3D drawings reconstructed for visualization; small chamfers, thread forms and internal fittings simplified. Existing XL nozzle datum and groove-mount height retained.',
 sink_length=42.7,sink_diameter=22.3,fins=11,block_size=[23,16,11.5],nozzle_tip=tip)
meta['reference_hotend']['rear_clamp_center']=[tip[0],tip[1]+12.5,tip[2]+4]
for mesh in meta['meshes']:
 if not mesh.get('assembly_detail') and 'fan-shroud (1) (1)' in mesh['path'] and min(mesh['color'])>.4:
  mesh['print_support']=True

# Rat Rig's CAD supplies the cap and cable exit. Correct its coarse thread to the P&F M8x1 drawing.
probe_step=REF/'RatRig-SuperPINDA.step'
reader=STEPControl_Reader();reader.ReadFile(str(probe_step));reader.TransferRoots();probe_shape=reader.OneShape()
probe_bounds=next(m['bounds'] for m in meta['meshes'] if 'PINDA Probe (2)' in m['path'] and not m.get('assembly_detail'))
probe_origin=[(probe_bounds[0]+probe_bounds[3])/2,(probe_bounds[1]+probe_bounds[4])/2,probe_bounds[2]]
probe_height=probe_bounds[5]-probe_bounds[2];probe_parts=[]
for name,low,high,shift in [('SuperPINDA sensing cap',-.01,5,0),('SuperPINDA cable exit',40,50.01,probe_height-40)]:
 shape=BRepAlgoAPI_Common(probe_shape,BRepPrimAPI_MakeBox(gp_Pnt(-6,-6,low),12,12,high-low).Shape()).Shape()
 mesh=tessellate(shape,lambda x,y,z:(probe_origin[0]+x,probe_origin[1]+y,probe_origin[2]+z+shift));mesh.update(name=name,material='black');probe_parts.append(mesh)
PITCH[8]=1
p,idx=thread_mesh(8,probe_height-5)
thread=dict(name='SuperPINDA M8x1 threaded body',material='metal',positions=[round(v+probe_origin[k%3]+(probe_height if k%3==2 else 0),5) for k,v in enumerate(p)],indices=idx)
probe_parts.append(thread)
probe_cable_start=[probe_origin[0],probe_origin[1],probe_origin[2]+probe_height+10]
meta['reference_probe']=dict(parts=probe_parts,origin=probe_origin,body_height=probe_height,thread_diameter=8,thread_pitch=1,
 source='https://lab.ratrig.com/cad_library/',sha256=hashlib.sha256(probe_step.read_bytes()).hexdigest(),
 thread_reference='https://files.pepperl-fuchs.com/webcat/navi/productInfo/pds/70134664_eng.pdf',
 basis='Rat Rig HW2901EC cap and cable exit, corrected M8x1 thread from P&F drawing; existing XL sensor datum/body height retained. Cable routing is a visual reconstruction.',
 cable_radius=1.75,cable_route=[probe_cable_start,[probe_origin[0],probe_origin[1],74],[-130,-165,78],[-134,-157,75],[-135,-147,65],[-140,-137,56],[-151,-119,56],[-151,-99,56]])
(ROOT/'assets/model.json').write_text(json.dumps(meta,separators=(',',':')),encoding='utf-8')
print(dict(noctua_vertices=len(rotor['positions'])//3,hotend_parts=len(parts),metadata_bytes=(ROOT/'assets/model.json').stat().st_size))
