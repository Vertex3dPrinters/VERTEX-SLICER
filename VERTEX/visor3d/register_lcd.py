"""Carry the LCD texture only when its four actual CAD corners still match."""
import json
import math
from pathlib import Path
import struct
import sys

ROOT=Path(__file__).resolve().parent
assets=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'assets'
previous=json.loads((ROOT/'assets/alignment.json').read_text())['lcd_surface_cad']
model=json.loads((assets/'model.json').read_text())
alignment=json.loads((assets/'alignment.json').read_text())
binary=(assets/'model.bin').read_bytes()
angle=previous['rotation_x'];normal=(0,-math.sin(angle),math.cos(angle))
center=[previous['center'][i]-previous['offset_mm']*normal[i] for i in range(3)]
width,height=previous['size']
corners=[[center[0]+sx*width/2,center[1]+sy*height/2*math.cos(angle),center[2]+sy*height/2*math.sin(angle)] for sx in (-1,1) for sy in (-1,1)]
matches=[];panel=[]
for i,mesh in enumerate(model['meshes']):
    path='/'.join(mesh['path'])
    if '/LCD MMU/' not in path:continue
    if '/m:1/m/' in path:panel.append(mesh['bounds'])
    entry=mesh['position'];values=struct.unpack_from('<'+str(entry['count'])+'f',binary,entry['offset'])
    points=list(zip(values[::3],values[1::3],values[2::3]))
    if all(min(math.dist(c,p) for p in points)<.003 for c in corners):matches.append(i)
assert matches,'LCD geometry changed: remeasure its face before applying the old texture placement'
assert panel,'LCD housing not identified'
view_bounds=[min(b[k] for b in panel) for k in range(3)]+[max(b[k] for b in panel) for k in range(3,6)]
alignment['lcd_surface_cad']=dict(previous,source_sha256=model['sha256'],source_mesh=matches[0],view_bounds=view_bounds,
    basis='Four corners verified against this revision within 0.003 mm; housing bounds collected by component path')
(assets/'alignment.json').write_text(json.dumps(alignment,indent=2),encoding='utf-8')
print('LCD face registered:',matches,'housing bounds:',view_bounds)
