"""Replace the visual spacers and LCD knob, retaining the original CAD buffers."""
import ast,json,struct,shutil
from pathlib import Path
from collections import defaultdict
ROOT=Path(__file__).resolve().parent
meta=json.loads((ROOT/'assets/model.json').read_text(encoding='utf-8'))
if any(m['name']=='MK4 xLCD knob R2' for m in meta['meshes']):raise SystemExit('Visual replacement already prepared')
binary=bytearray((ROOT/'assets/model.bin').read_bytes())
env={'struct':struct,'defaultdict':defaultdict,'original':binary}
source=ast.parse((ROOT/'prepare_mechanisms.py').read_text(encoding='utf-8'))
for node in source.body:
 if isinstance(node,ast.FunctionDef) and node.name in ('vertices','components'):exec(compile(ast.Module(body=[node],type_ignores=[]),'CAD component extraction','exec'),env)
for mesh in meta['meshes']:
 if any('SPACERS M4x10mm' in n for n in mesh['path']):
  vertices,solids=env['components'](mesh)
  mesh['round_spacers']=[]
  for ids in solids:
   points=[vertices[i] for i in set(ids)]
   mesh['round_spacers'].append([(min(v[k] for v in points)+max(v[k] for v in points))/2 for k in range(3)])
  assert len(mesh['round_spacers'])==13
knobs=[m for m in meta['meshes'] if 'LCD KNOB' in m['path']];assert len(knobs)==2
transform=knobs[0]['placement'];stl=ROOT/'assets/xlcd-knob-R2.stl'
if not stl.exists():shutil.copy2(Path.home()/'Downloads/xlcd-knob-R2.stl',stl)
data=stl.read_bytes();count=struct.unpack_from('<I',data,80)[0];assert len(data)==84+count*50
positions=[];normals=[]
for i in range(count):
 n=struct.unpack_from('<fff',data,84+i*50)
 for j in range(3):
  x,y,z=struct.unpack_from('<fff',data,84+i*50+12+12*j)
  local=[x+3.8,y-10.6404,z-7.5797]
  positions.extend(sum(transform[k][a]*local[a] for a in range(3))+transform[k][3] for k in range(3))
  normals.extend(sum(transform[k][a]*n[a] for a in range(3)) for k in range(3))
def store(values,fmt):
 offset=len(binary);binary.extend(struct.pack('<'+fmt*len(values),*values));return {'offset':offset,'count':len(values)}
mesh=dict(name='MK4 xLCD knob R2',path=['VERTEX XL v219','LCD KNOB','MK4 xLCD knob R2'],
 color=[.012,.012,.012],position=store(positions,'f'),normal=store(normals,'f'),index=store(list(range(len(positions)//3)),'I'),
 bounds=[min(positions[k::3]) for k in range(3)]+[max(positions[k::3]) for k in range(3)],placement=transform,
 source='https://www.printables.com/model/451501-mk4mk39-printable-parts/files',license='GPL-2.0',author='Prusa Research')
meta['meshes']=[m for m in meta['meshes'] if m not in knobs]+[mesh];meta['bytes']=len(binary)
(ROOT/'assets/model.bin').write_bytes(binary);(ROOT/'assets/model.json').write_text(json.dumps(meta),encoding='utf-8')
print({'round_spacers':13,'knob_triangles':count,'bytes':len(binary)})
