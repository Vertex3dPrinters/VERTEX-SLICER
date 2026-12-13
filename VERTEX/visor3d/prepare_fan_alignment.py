"""Seat the complete 5015 blower against the two XL plastic mounting holes."""
import json,math,struct
from pathlib import Path
ROOT=Path(__file__).resolve().parent
meta=json.loads((ROOT/'assets/model.json').read_text())
assert meta['sha256']=='6634f4a7a9c1014429c5d212528d3fabb43f533ad79570fb93ead58270e09f3f','Review mount bores for a different CAD revision'
if meta.get('fan_alignment'):
 print('Blower alignment already applied');raise SystemExit
bores=json.loads((ROOT/'manual/cad-bores.json').read_text())
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def sub(a,b):return [a[i]-b[i] for i in range(3)]
def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def unit(a):return [x/math.sqrt(dot(a,a)) for x in a]
fan=next(m for m in meta['meshes'] if m.get('mechanism',{}).get('id')=='print_fan')
n=fan['mechanism']['axis']
mounts={};fan_points={}
for b in bores:
 path='/'.join(b['path']);a=b['start'];c=b['end'];d=sub(c,a)
 if math.sqrt(dot(d,d))<.1:continue
 d=unit(d)
 if abs(dot(d,n))<.999:continue
 if 'Radial-Cooling-Fan' in path and abs(b['radius']-2.25)<.01:
  key=round(a[0]);points=fan_points.setdefault(key,[]);points.extend([a,c])
 if '=>[0:1:1:316]' in path and abs(b['radius']-1.65)<.01 and max(a[1],c[1])<-190 and 25<(a[2]+c[2])/2<65:
  key=round(a[0]);points=mounts.setdefault(key,[]);points.extend([a,c])
assert len(fan_points)==len(mounts)==2
source=[max(fan_points[k],key=lambda p:dot(p,n)) for k in sorted(fan_points)]
target=[min(mounts[k],key=lambda p:dot(p,n)) for k in sorted(mounts)]
v=sub(source[1],source[0]);w=sub(target[1],target[0])
v=[v[i]-n[i]*dot(v,n) for i in range(3)];w=[w[i]-n[i]*dot(w,n) for i in range(3)]
angle=math.atan2(dot(n,cross(v,w)),dot(v,w));c=math.cos(angle);s=math.sin(angle)
R=[[c*(i==j)+(1-c)*n[i]*n[j]+s*([[0,-n[2],n[1]],[n[2],0,-n[0]],[-n[1],n[0],0]][i][j]) for j in range(3)] for i in range(3)]
def rotate(p):return [dot(row,p) for row in R]
sc=[sum(p[i] for p in source)/2 for i in range(3)];tc=[sum(p[i] for p in target)/2 for i in range(3)];t=sub(tc,rotate(sc))
def transform(p):return [v+t[i] for i,v in enumerate(rotate(p))]
errors=[math.dist(transform(a),b) for a,b in zip(source,target)]
assert max(errors)<.15,'Mounting pitch exceeds the 0.15 mm radial clearance of an M3 screw in the plastic bore'
binary=bytearray((ROOT/'assets/model.bin').read_bytes())
parts=[]
for mesh in meta['meshes']:
 if mesh.get('assembly_detail') or not any('Radial-Cooling-Fan' in p for p in mesh['path']):continue
 parts.append(mesh['position']['offset'])
 for key,operation in [('position',transform),('normal',rotate)]:
  field=mesh.get(key)
  if not field:continue
  for i in range(0,field['count'],3):
   offset=field['offset']+i*4;struct.pack_into('<fff',binary,offset,*operation(struct.unpack_from('<fff',binary,offset)))
 points=list(struct.iter_unpack('<fff',binary[mesh['position']['offset']:mesh['position']['offset']+mesh['position']['count']*4]))
 mesh['bounds']=[min(p[i] for p in points) for i in range(3)]+[max(p[i] for p in points) for i in range(3)]
 if mesh.get('mechanism'):
  mesh['mechanism']['pivot']=transform(mesh['mechanism']['pivot']);mesh['mechanism']['axis']=rotate(mesh['mechanism']['axis'])
meta['fan_alignment']=dict(rotation=R,translation=t,source_holes=source,plastic_holes=target,mount_axis=n,max_mount_error_mm=max(errors),angle_degrees=math.degrees(angle),parts=parts,
 basis='Rigid fit to the two analytic mounting bores in the XL extruder plastic; whole housing, rotor and connector transformed together. No scaling.')
(ROOT/'assets/model.bin.tmp').write_bytes(binary);(ROOT/'assets/model.json.tmp').write_text(json.dumps(meta,separators=(',',':')),encoding='utf-8')
(ROOT/'assets/model.bin.tmp').replace(ROOT/'assets/model.bin');(ROOT/'assets/model.json.tmp').replace(ROOT/'assets/model.json')
print(dict(angle_degrees=math.degrees(angle),translation=t,max_mount_error_mm=max(errors),parts=len(parts)))
