"""Convert the original VERTEX sheet logo paths to SVG, PNG and Windows ICO."""
import struct
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

workspace = Path(__file__).resolve().parents[2]
tool = sys.argv[1]
reference = workspace / 'vertex_slicer/reference'
source = ET.parse(workspace / 'perfiles_prusaslicer/nuevos_rapidos/assets/vertex_xl.svg')
paths = [p for p in source.iter() if p.get('id') in ('path3579', 'path3581')]
assert len(paths) == 2
svg = ET.Element('svg', xmlns='http://www.w3.org/2000/svg', width='1140', height='1140', viewBox='0 0 1140 1140')
ET.SubElement(svg, 'path', d=re.split('[zZ]', paths[0].get('d'), maxsplit=1)[0]+'z', fill='#ffffff')
for path in paths:
    ET.SubElement(svg, 'path', d=path.get('d'), fill='#000000', stroke='#000000', **{'stroke-width':'0.495229', 'stroke-linejoin':'round'})
target = reference / 'vertex-triangle.svg'
ET.ElementTree(svg).write(target, encoding='utf-8')
a,b,c,d = map(float, subprocess.check_output([tool,str(target)]).split())
span = max(c-a,d-b)*1.14
svg.set('viewBox', f'{(a+c-span)/2} {(b+d-span)/2} {span} {span}')
svg.set('width','256');svg.set('height','256')
ET.ElementTree(svg).write(target, encoding='utf-8')

def chunk(kind, data):
    return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)

frames = []
with tempfile.TemporaryDirectory() as temporary:
    for size in (16,24,32,48,64,128,192,256):
        raw = Path(temporary)/'pixels.rgba'
        subprocess.run([tool,str(target),str(size),str(raw)],check=True)
        data = raw.read_bytes()
        assert len(data) == size*size*4
        scanlines = b''.join(b'\0'+data[y*size*4:(y+1)*size*4] for y in range(size))
        png = b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',size,size,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(scanlines))+chunk(b'IEND',b'')
        (reference/f'vertex-triangle-{size}.png').write_bytes(png)
        frames.append((size,png))
offset=6+16*len(frames)
directory=b''
for size,png in frames:
    directory+=struct.pack('<BBBBHHII',size%256,size%256,0,0,1,32,len(png),offset)
    offset+=len(png)
icon=struct.pack('<HHH',0,1,len(frames))+directory+b''.join(png for _,png in frames)
(workspace/'perfiles_prusaslicer/instalador/vertex.ico').write_bytes(icon)
(reference/'vertex.ico').write_bytes(icon)
print('PASS: original vector paths reused; transparent multi-size Windows icon created')
