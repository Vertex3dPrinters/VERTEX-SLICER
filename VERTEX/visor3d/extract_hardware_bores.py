"""Read analytic mounting bores from the cached XL STEP, without modifying CAD."""
import json,math
from pathlib import Path
from OCP.XCAFApp import XCAFApp_Application
from OCP.BinXCAFDrivers import BinXCAFDrivers
from OCP.TDocStd import TDocStd_Document
from OCP.TCollection import TCollection_ExtendedString
from OCP.XCAFDoc import XCAFDoc_DocumentTool
from OCP.TDF import TDF_Label
from OCP.collections import Sequence_TDF_Label
from OCP.TopLoc import TopLoc_Location
from OCP.TDataStd import TDataStd_Name
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE,TopAbs_REVERSED,TopAbs_WIRE,TopAbs_VERTEX
from OCP.TopoDS import TopoDS
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder,GeomAbs_Plane,GeomAbs_Cone
from OCP.BRep import BRep_Tool
from OCP.BRepTools import BRepTools
from OCP.gp import gp_Pnt,gp_Vec
root=Path(__file__).resolve().parent
app=XCAFApp_Application.GetApplication_s();BinXCAFDrivers.DefineFormat_s(app)
doc=TDocStd_Document(TCollection_ExtendedString('BinXCAF'))
print(app.Open(TCollection_ExtendedString(str(next((root/'assets/revision-6634f4a7').glob('*.xbf')))),doc),flush=True)
doc=app.GetDocument(1)
tool=XCAFDoc_DocumentTool.ShapeTool_s(doc.Main());roots=Sequence_TDF_Label();tool.GetFreeShapes(roots);holes=[];seats=[];mount_planes=[];countersinks=[]
print('roots',roots.Length(),flush=True)
def name(label):
 attr=TDataStd_Name();return attr.Get().ToExtString() if label.FindAttribute(TDataStd_Name.GetID_s(),attr) else ''
def walk(label,location,parents):
 path=parents+[name(label)]
 if tool.IsReference_s(label):
  target=TDF_Label();tool.GetReferredShape_s(label,target);walk(target,location.Multiplied(tool.GetLocation_s(label)),path);return
 if tool.IsAssembly_s(label):
  children=Sequence_TDF_Label();tool.GetComponents_s(label,children)
  for i in range(1,children.Length()+1):walk(children.Value(i),location,path)
  return
 shape=tool.GetShape_s(label)
 if shape.IsNull():return
 exp=TopExp_Explorer(shape,TopAbs_FACE)
 while exp.More():
  face=TopoDS.Face(exp.Current());exp.Next();s=BRepAdaptor_Surface(face)
  if s.GetType()==GeomAbs_Cone and any(p in ('TopMount','TopMount right screw','CoverBody V2.1','CoverBottom') for p in path):
   axis=s.Cone().Axis();origin=axis.Location();direction=axis.Direction();ends=[]
   for v in [s.FirstVParameter(),s.LastVParameter()]:
    p=s.Value(s.FirstUParameter(),v);t=(p.X()-origin.X())*direction.X()+(p.Y()-origin.Y())*direction.Y()+(p.Z()-origin.Z())*direction.Z()
    centre=gp_Pnt(origin.X()+t*direction.X(),origin.Y()+t*direction.Y(),origin.Z()+t*direction.Z());radius=p.Distance(centre);centre.Transform(location.Transformation())
    ends.append(dict(centre=[centre.X(),centre.Y(),centre.Z()],radius=radius))
   ends.sort(key=lambda e:e['radius'])
   if .8<ends[0]['radius']<2.8 and 2.5<ends[1]['radius']<5.2:countersinks.append(dict(path=path,small=ends[0],large=ends[1]))
  if s.GetType()==GeomAbs_Plane:
   if any('REINFORCEMENTS' in n for n in path):
    origin=s.Plane().Location().Transformed(location.Transformation());n=s.Plane().Axis().Direction().Transformed(location.Transformation());normal=[n.X(),n.Y(),n.Z()]
    if face.Orientation()==TopAbs_REVERSED:normal=[-v for v in normal]
    vertices=TopExp_Explorer(face,TopAbs_VERTEX);points=[]
    while vertices.More():
     p=BRep_Tool.Pnt_s(TopoDS.Vertex(vertices.Current())).Transformed(location.Transformation());vertices.Next();points.append([p.X(),p.Y(),p.Z()])
    if points:mount_planes.append(dict(path=path,origin=[origin.X(),origin.Y(),origin.Z()],normal=normal,bounds=[min(p[k] for p in points) for k in range(3)]+[max(p[k] for p in points) for k in range(3)]))
   wires=TopExp_Explorer(face,TopAbs_WIRE)
   while wires.More():
    wire=TopoDS.Wire(wires.Current());wires.Next();vertices=TopExp_Explorer(wire,TopAbs_VERTEX);points=[]
    while vertices.More():
     point=BRep_Tool.Pnt_s(TopoDS.Vertex(vertices.Current())).Transformed(location.Transformation());vertices.Next();p=[point.X(),point.Y(),point.Z()]
     if all(math.dist(p,q)>.001 for q in points):points.append(p)
    if len(points)!=6:continue
    centre=[sum(p[k] for p in points)/6 for k in range(3)];radii=[math.dist(p,centre) for p in points];radius=sum(radii)/6
    if max(radii)-min(radii)>.05 or not 2.5<radius<12:continue
    if any(abs(min(math.dist(p,q) for q in points if q!=p)-radius)>.05 for p in points):continue
    n=s.Plane().Axis().Direction().Transformed(location.Transformation());normal=[n.X(),n.Y(),n.Z()]
    if face.Orientation()==TopAbs_REVERSED:normal=[-v for v in normal]
    seats.append(dict(path=path,centre=centre,normal=normal,across_flats=radius*math.sqrt(3),floor=wire.IsSame(BRepTools.OuterWire_s(face))))
  if s.GetType()!=GeomAbs_Cylinder:continue
  internal=face.Orientation()==TopAbs_REVERSED
  if not internal and not any('SUPPORT RODS' in n for n in path):continue
  cylinder=s.Cylinder();r=cylinder.Radius()
  if not .8<=r<=7:continue
  axis=cylinder.Axis();origin=axis.Location();direction=axis.Direction();lo=s.FirstVParameter();hi=s.LastVParameter()
  if not all(math.isfinite(v) for v in [lo,hi]) or hi-lo<.4:continue
  p=gp_Pnt(origin.X()+direction.X()*lo,origin.Y()+direction.Y()*lo,origin.Z()+direction.Z()*lo).Transformed(location.Transformation())
  q=gp_Pnt(origin.X()+direction.X()*hi,origin.Y()+direction.Y()*hi,origin.Z()+direction.Z()*hi).Transformed(location.Transformation())
  holes.append(dict(path=path,internal=internal,radius=r,start=[p.X(),p.Y(),p.Z()],end=[q.X(),q.Y(),q.Z()],angle=s.LastUParameter()-s.FirstUParameter()))
for i in range(1,roots.Length()+1):walk(roots.Value(i),TopLoc_Location(),[])
(root/'manual/cad-bores.json').write_text(json.dumps(holes,indent=2),encoding='utf-8')
(root/'manual/cad-nut-seats.json').write_text(json.dumps(seats,indent=2),encoding='utf-8')
(root/'manual/cad-mount-planes.json').write_text(json.dumps(mount_planes,indent=2),encoding='utf-8')
(root/'manual/cad-countersinks.json').write_text(json.dumps(countersinks,indent=2),encoding='utf-8')
print({'analytic_bores':len(holes)})
print({'hex_seats':len(seats)})
