"""Extract the original L wordmark; keep the original sheet artwork unchanged."""
import copy
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

root=Path(__file__).resolve().parent
source=root.parent/'vertex_slicer/reference/Vertex/vertex_l.svg'
tree=ET.parse(source)
paths={p.get('id'):p for p in tree.iter() if p.tag.endswith('path')}
ids=['path'+str(i) for i in range(1571,1592,2)]
assert all(i in paths for i in ids)
(root/'assets/vertex-l-sheet.svg').write_bytes(source.read_bytes())
svg=ET.Element('svg',xmlns='http://www.w3.org/2000/svg',width='1140',height='1140',viewBox='0 0 1140 1140')
for id in ids:
    p=copy.deepcopy(paths[id]);p.tag='path';p.attrib.pop('transform',None)
    p.set('style',p.get('style').replace('#ffffff','#000000'))
    svg.append(p)
target=root/'assets/vertex-l-wordmark.svg'
ET.ElementTree(svg).write(target,encoding='utf-8')
a,b,c,d=map(float,subprocess.check_output([sys.argv[1],str(target)]).split())
svg.set('viewBox',f'{a-1} {b-1} {c-a+2} {d-b+2}')
svg.set('width',str(c-a+2));svg.set('height',str(d-b+2))
ET.ElementTree(svg).write(target,encoding='utf-8')
# Place the original triangle beside the original wordmark, without redrawing letters.
triangle=ET.SubElement(svg,'svg',x=str(a-73),y=str(b),width='64',height=str(d-b),viewBox='14 1048 90 84')
for id in ('path1593','path1595'):
    p=copy.deepcopy(paths[id]);p.tag='path';p.attrib.pop('transform',None)
    p.set('style',p.get('style').replace('#ffffff','#000000'));triangle.append(p)
svg.set('viewBox',f'{a-74} {b-1} {c-a+75} {d-b+2}')
svg.set('width',str(c-a+75))
ET.ElementTree(svg).write(root/'assets/vertex-l-logo.svg',encoding='utf-8')
print('PASS: original L sheet and black vector wordmark extracted')
