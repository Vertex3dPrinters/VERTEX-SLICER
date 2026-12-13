"""Mounting hardware inventory: manual sizes, analytic CAD axes and explicit revision differences."""
import json,math,re
from pathlib import Path
from collections import defaultdict,Counter
ROOT=Path(__file__).resolve().parent
meta=json.loads((ROOT/'assets/model.json').read_text(encoding='utf-8'))
meshes={tuple(m['path']):m for m in meta['meshes']};bores=json.loads((ROOT/'manual/cad-bores.json').read_text())
nut_seats=json.loads((ROOT/'manual/cad-nut-seats.json').read_text())
mount_planes=json.loads((ROOT/'manual/cad-mount-planes.json').read_text())
countersinks=json.loads((ROOT/'manual/cad-countersinks.json').read_text())
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def sub(a,b):return [x-y for x,y in zip(a,b)]
def add(a,b,k=1):return [x+k*y for x,y in zip(a,b)]
def unit(v):return [x/math.sqrt(dot(v,v)) for x in v]
def canon(h):
 d=unit(sub(h['end'],h['start']));i=max(range(3),key=lambda k:abs(d[k]))
 if d[i]<0:d=[-x for x in d]
 p=h['start'];anchor=add(p,d,-dot(p,d));return d,anchor
lines={};all_faces=defaultdict(list)
aliases={tuple(path[:-2]):path for path in meshes}
for h in bores:
 if not h.get('internal',True):continue
 if tuple(h['path']) not in meshes and tuple(h['path'][:-2]) in aliases:h['path']=list(aliases[tuple(h['path'][:-2])])
 path=tuple(h['path'])
 if path not in meshes or h['angle']<.2:continue
 d,a=canon(h);key=(path,tuple(round(x,3) for x in d),tuple(round(x,2) for x in a))
 face=(round(h['radius'],3),round(min(dot(h['start'],d),dot(h['end'],d)),3),round(max(dot(h['start'],d),dot(h['end'],d)),3))
 if face not in all_faces[key]:all_faces[key].append(face)
 if h['angle']<6.15:continue
 if key not in lines:lines[key]=dict(path=list(path),axis=d,origin=a,faces=[])
 if face not in lines[key]['faces']:lines[key]['faces'].append(face)
items=[];seen=set();unmatched=[]
def add_item(kind,d,length,head,out,path,page,evidence='CAD bore + assembly manual',**extra):
 key=(kind,d,tuple(round(x,1) for x in head),tuple(round(x,2) for x in out))
 if key in seen:return
 seen.add(key);items.append(dict(kind=kind,diameter=d,length=length,head=head,out=out,path=path,manual_pdf_page=page,evidence=evidence,**extra))
def rule(path,r,d):
 name='/'.join(path).upper()
 if '2020_20MM' in name:return 4,10,18,'tnut'
 if 'ALUMINIUM PROFILES' in name:return None
 if 'SUPPORT RODS' in name:return None
 if 'Z TOP REINFORCEMENTS' in name:return (5,12,31,'none') if abs(d[2])>.9 else (4,12,30,'tnut')
 if 'Z BOTTOM REINFORCEMENTS' in name:return (5,12,28,'none') if abs(d[2])>.9 else (4,12,27,'tnut')
 if 'Z SUPPORT' in name:return 4,10,25,'tnut'
 if 'Y LINEAR RODS HOLDERS' in name:return 4,12,43,'tnut'
 if 'Y MOTOR HOLDER' in name:return (3,10,39,'none') if r<2 else (4,12,39,'tnut')
 if '/TENSIONER/' in name:return ((3,20,50,'nyloc') if abs(d[1])>.9 else (3,25,41,'nyloc')) if r<2 else (4,12,41,'tnut')
 if 'Z MOTOR HOLDERS' in name:return (3,8,71,'none') if r<2 else None if abs(d[2])>.9 else (4,10 if abs(d[0])>.9 else 12,70,'tnut')
 if 'Z TOP LEFT' in name or 'Z TOP RIGHT' in name:return 4,12,75,'tnut'
 if 'Y CARRIAGE NEW' in name:return (3,10,48,'none') if 1.45<r<1.6 else None
 if 'HEATBED CABLE COVER' in name:return 3,10,54,'none'
 if 'SPACERS ' in name or 'HEATBED' in name:return None
 if 'CABLE COVER' in name:return 3,10,119,'hex'
 if 'EINSY_RAMBO' in name:return (3,10,118,'none') if abs(r-1.5)<.1 else None
 if 'RAMBO BOX (1)' in name:return (4,10,116,'tnut') if r>2.3 else (3,10,118,'hex')
 if 'RAMBO COVER' in name:return 3,10,123,'hex'
 if 'LCD SUPPORT' in name:return 4,10,114,'tnut'
 if '/LCD MMU/M:' in name:return None
 if 'GREEN (1) (1)' in name:return 3,10,113,'none'
 if 'PLASTIC PARTS (4)' in name:return 3,14 if r<1.7 else 30,57,'hex'
 if 'RAIL 400MM' in name or 'MGN12C1R300' in name:
  b=meshes[tuple(path)]['bounds']
  if max(b[i+3]-b[i] for i in range(3))<350:return None
  return 3,8 if 'RAIL 400MM' in name else 14,65 if 'RAIL 400MM' in name else 44,'hex'
 if 'TRAPEZOID NUTS' in name:return 3,14,58,'none'
 if 'TopMount' in path and r<2:return None
 if 'CoverBottom' in path and r<2:return None
 if 'TOPMOUNT' in name or 'COVERBODY' in name or 'COVERBOTTOM' in name:return (4,10,108,'tnut') if r>2.3 else (3,10,108,'hex')
 if 'PSU PLUG' in name:return 3,10,108,'hex'
 if 'NOCTUA' in name:return 3,14,95,'none'
 if 'RADIAL-COOLING-FAN' in name:return (3,20,98,'none') if r<2.4 else None
 if 'CABLE-HOLDER' in name:return 3,40,103,'hex'
 if 'X-CARRIAGE-BACK' in name:return 3,10,105,'hex'
 if 'FILAMENT-SENSOR' in name:return 2,8,88,'none'
 if 'FAN-SHROUD' in name:return 3,20,97,'square'
 if 'EXTRUSOR MMU2S' in name and (path[-2]=='=>[0:1:1:317]' or 'COVER (1)' in name):return 3,10,89,'hex'
 return None
# Separate disjoint mounting bores when mirrored supports share a compound CAD label.
mount_lines=[]
for line_key,line in lines.items():
 segments=sorted(line['faces'],key=lambda f:f[1]);clusters=[]
 for face in segments:
  if clusters and face[1]-clusters[-1]['high']<=12:
   clusters[-1]['high']=max(clusters[-1]['high'],face[2]);clusters[-1]['faces'].append(face)
  else:clusters.append(dict(high=face[2],faces=[face]))
 for cluster in clusters:mount_lines.append((line_key,{**line,'faces':cluster['faces']}))
for line_key,line in mount_lines:
 faces=all_faces[line_key];valid=[f for f in line['faces'] if .85<=f[0]<=(3.01 if 'ALUMINIUM PROFILES' in line['path'] else 2.8)]
 if not valid:continue
 r=min(f[0] for f in valid);d=line['axis'];path=line['path'];spec=rule(path,r,d)
 if not spec:continue
 diameter,length,page,nut=spec
 if 'MGN12C1R300' in '/'.join(path).upper() or 'RAIL 400MM' in '/'.join(path).upper():
  # Rails are fastened at their ends in this revision, not at every unused rail hole.
  axis=1 if 'MGN12C1R300' in '/'.join(path).upper() else 0
  bounds=meshes[tuple(path)]['bounds'];c=add(line['origin'],d,sum(f[1]+f[2] for f in valid)/(2*len(valid)))
  edge_distance=min(abs(c[axis]-bounds[axis]),abs(c[axis]-bounds[axis+3]))
  if 'RAIL 400MM' in '/'.join(path).upper():
   if not 25<edge_distance<50:continue
  elif edge_distance>35:continue
 selected=[f for f in valid if abs(f[0]-r)<.12];lo=min(f[1] for f in selected);hi=max(f[2] for f in selected)
 if hi-lo>65:continue
 a=add(line['origin'],d,lo);b=add(line['origin'],d,hi)
 counters=[f for f in faces if r+.45<f[0]<5.8 and (abs(f[1]-hi)<.6 or abs(f[2]-lo)<.6)]
 if counters:
  c=max(counters,key=lambda f:f[0]);side=1 if abs(c[1]-hi)<abs(c[2]-lo) else -1
 else:
  centre=[(meshes[tuple(path)]['bounds'][k]+meshes[tuple(path)]['bounds'][k+3])/2 for k in range(3)]
  side=1 if dot(sub(b,centre),d)>=dot(sub(centre,a),d) else -1
 head=b if side==1 else a;out=[side*x for x in d]
 name='/'.join(path).upper()
 if 'Y MOTOR HOLDER' in name and diameter==3:head=max([a,b],key=lambda p:p[0]);out=[1,0,0]
 if '/TENSIONER/' in name and diameter==3 and abs(d[0])>.9:
  head=[-10.97324,-374.0403,-309.31905];out=[-1,0,0];nut='none'
 if 'Z MOTOR HOLDERS' in name and diameter==3:head=max([a,b],key=lambda p:p[2]);out=[0,0,1]
 if 'Z MOTOR HOLDERS' in name and diameter==4 and abs(d[0])>.9:
  side=1 if (a[0]+b[0])>0 else -1;head=b if side>0 else a;out=[side,0,0]
 if 'NOCTUA' in name:head=min([a,b],key=lambda p:p[0]);out=[-1,0,0]
 if 'NOCTUA' in name and (head[1]<-175 or head[2]<50):continue
 if 'FAN-SHROUD' in name:
  # The shared M3x20 starts on the Noctua's outer face, not inside the duct.
  face=min(p[0] for h in bores if any('Noctua-NF-A4x10' in name for name in h['path']) and h.get('internal',True) and h['angle']>6.15 and h['radius']<2.8 for p in [h['start'],h['end']])
  head=[face,head[1],head[2]];out=[-1,0,0]
 if 'RADIAL-COOLING-FAN' in name:
  head=a;out=[-x for x in d]
  if meta.get('fan_alignment'):
   fit=meta['fan_alignment'];head=[dot(row,head)+fit['translation'][i] for i,row in enumerate(fit['rotation'])];out=[dot(row,out) for row in fit['rotation']]
 if 'EINSY_RAMBO' in name:head=min([a,b],key=lambda p:p[0]);out=[-1,0,0]
 if 'Y CARRIAGE NEW' in name:head=max([a,b],key=lambda p:p[2]);out=[0,0,1]
 if page==113:
  # The case pilot holes receive the threads; heads sit on the rear PCB mounting lugs.
  pcb=list({tuple(round(v,3) for v in h['start']+h['end']):h for h in bores if 'm' in h['path'] and 'LCD MMU' in h['path'] and abs(h['radius']-1.5)<.01 and abs(h['start'][0]-head[0])<.6 and h['start'][2]<-320}.values())
  assert len(pcb)==1,'LCD screw needs its matching rear PCB clearance hole'
  out=[0,.5,-math.sqrt(3)/2];head=max([pcb[0]['start'],pcb[0]['end']],key=lambda p:dot(p,out))
 if 'PLASTIC PARTS (4)' in name:
  if abs(d[0])>.99 and head[0]>200 and head[2]<70:
   if head[0]<210:continue
   head=max([a,b],key=lambda p:p[0]);out=d;length=25;page=64;nut='nyloc'
  elif abs(d[1])<.9 or abs(head[0])<210:continue
  if abs(head[0])>225:length=14;page=60;nut='none'
 if 'Z TOP REINFORCEMENTS' in name and head[1]<-120:page=74
 if 'RAMBO BOX (1)' in name and diameter==3:
  board_mount=abs(d[0])>.9 and -81<head[1]<-17 and (abs(head[2]+33.64)<.2 or abs(head[2]+128.64)<.2)
  if not board_mount:continue
  nut='square'
 if path[-2]=='=>[0:1:1:317]':
  # Motor casing bores and unused holes are not additional assembled fasteners.
  if abs(d[1])>.9 and any(abs(head[0]-x)<.2 for x in [-170.01,-139.01]) and abs(head[2]-79.57)<.2:continue
  upper_mount=abs(d[1])>.9 and any(abs(head[0]-x)<.2 for x in [-170.01,-139.01]) and abs(head[2]-110.57)<.2
  if upper_mount:head=b;out=d;length=40;page=87;nut='none'
  if abs(d[0])>.9 and any(abs(head[1]-y)<.2 for y in [-191.67,-159.67]) and any(abs(head[2]-z)<.2 for z in [35.57,67.57]):continue
  # These are the inner ends of the two blower joints; their M3x20 heads are on the fan.
  if abs(d[1])>.6 and abs(d[2])>.7:continue
  if abs(head[0]+146.23)<.1 and abs(head[2]-94.94)<.1 and abs(d[1])>.99:
   if head[1]>-170:continue
   length=18;page=78;nut='none';out=[0,-1,0]
  if abs(head[1]+168.67)<.1 and abs(head[2]-87.57)<.1 and abs(d[0])>.9:
   head=[-175.51,-168.67,87.57];out=[-1,0,0];length=40;page=93
   add_item('spring',3,11,add(head,out,-2),out,path,93)
  elif abs(d[2])>.9 and abs(head[0]+163.01)<.2 and abs(head[2]-115.07)<.2:length=40;page=93
  elif not upper_mount and abs(d[1])>.9 and hi-lo>6:
   length=40;page=84
   if abs(head[0]+166.51)<.2:head=b;out=d;page=87;nut='none'
  if abs(head[0]+160.51)<.2 and abs(head[2]-58.57)<.2:
   head=[head[0],-151.87,head[2]];out=[0,1,0];length=40;page=87;nut='none'
 opposite=min([a,b],key=lambda p:dot(p,out));grip=max(0,dot(sub(head,opposite),out))
 add_item('socket_screw',diameter,length,head,out,path,page,nut=nut,bore_exit=opposite,grip_mm=grip)
 if nut!='none':
  height=1.8 if nut=='square' else diameter*1.3 if nut=='nyloc' else diameter*.8
  # Nut pockets belong to the mating surface, independently of screw length.
  anchor=add(opposite,out,height)
  add_item(nut,diameter,height,anchor,[-v for v in out],path,page,mating_surface=opposite)
 if 'Y CARRIAGE NEW' in name:add_item('washer',3,.5,head,out,path,48)
 if 'ALUMINIUM PROFILES' in name:add_item('washer',5,1,head,out,path,17)
# Joints omitted by the automatic rules, located from the mating CAD bores/recesses.
for seat in nut_seats:
 if seat['path'][-2]=='=>[0:1:1:317]' and seat['floor'] and abs(seat['centre'][0]+113.01434)<.01 and abs(seat['normal'][2]-.7431448)<.001:
  add_item('hex',3,2.4,seat['centre'],seat['normal'],seat['path'],98,seat_locked=True,evidence='Measured rear hex pocket floor for the lower front-blower M3x20 screw')
holder=next(m for m in meta['meshes'] if 'Y BELT HOLDER' in m['path'] and not m.get('assembly_detail'))
for y in (-145.33,-183.86):
 add_item('socket_screw',3,10,[1.5,y,-292.133911],[0,0,-1],holder['path'],47,evidence='Manual M3x10; tapped carriage axes and measured belt-holder counterbore floors')
y_tensor=next(m['path'] for m in meta['meshes'] if 'TENSIONER' in m['path'] and not m.get('assembly_detail'))
add_item('nyloc',3,3.9,[9.52676,-374.0403,-309.31905],[1,0,0],y_tensor,41,seat_locked=True,evidence='Measured hex pocket floor on opposite side of the Y idler fork')
# Open POM nut pockets have no closed hexagonal wire; their upper clearance bore ends at the seat.
for screw in [i for i in items if i['kind']=='socket_screw' and i['manual_pdf_page']==58]:
 candidates=[h for h in bores if any('PLASTIC PARTS (4)' in p for p in h['path']) and abs(h['radius']-1.75)<.01 and math.dist(h['start'][:2],screw['head'][:2])<.05 and abs(h['end'][2]-h['start'][2])>5]
 assert candidates,'POM screw has no measured plastic pocket floor'
 z=min(min(h['start'][2],h['end'][2]) for h in candidates)
 add_item('hex',3,2.4,[*screw['head'][:2],z],[0,0,-1],screw['path'],58,seat_locked=True,evidence='Open nut pocket floor at the end of the measured X block clearance bore')
bed_cover=next(m['path'] for m in meta['meshes'] if 'heatbed cable cover' in m['path'] and not m.get('assembly_detail'))
for x,y,z in [(-142.59618,23.86543,-272.14),(-120.59618,23.86543,-272.14),(-131.59618,1.36543,-272.13392)]:
 add_item('hex',3,2.4,[x,y,z],[0,0,-1],bed_cover,54,seat_locked=True,evidence='Rear hex recess floors; centre fixing seats below the heatbed PCB')
top_path=next(m['path'] for m in meta['meshes'] if any('Z TOP REINFORCEMENTS' in p for p in m['path']) and not m.get('assembly_detail'))
for side in (-1,1):
 add_item('socket_screw',5,12,[side*207.57,-110.67,248.27],[side,0,0],top_path,31,evidence='Manual M5x12 and CAD radial clearance/counterbore floor')
bottom_path=next(m['path'] for m in meta['meshes'] if 'Z BOTTOM REINFORCEMENTS' in m['path'] and not m.get('assembly_detail'))
for side in (-1,1):
 add_item('socket_screw',5,12,[side*205.5,79.325,-321.72],[side,0,0],bottom_path,28,evidence='M5 lateral bore and measured head counterbore floor in lower rear brace')
x_path=next(m['path'] for m in meta['meshes'] if 'PLASTIC PARTS (4) (1)' in m['path'] and not m.get('assembly_detail'))
add_item('pin',3,14,[186.2187,-136.5357,62.7149],[0,1,0],x_path,63,evidence='Manual smooth M3x14 pin; measured idler bore axis, centred in fork')
box_path=next(m['path'] for m in meta['meshes'] if 'RAMBO BOX (1)' in m['path'] and not m.get('assembly_detail'))
for z in (-184.73,-141.73):
 add_item('socket_screw',3,10,[-202.52,-12.78,z],[0,-1,0],box_path,121,evidence='Two self-tapping mounts on left PCB edge, manual photograph and measured CAD bosses; no nuts')
# Current CAD has thirteen bed supports; preserve its revised layout rather than the older nine-point BOM.
spacer=next(m for m in meta['meshes'] if m.get('round_spacers'))
for centre in spacer['round_spacers']:
 head=[centre[0],centre[1],-268.85];out=[0,0,1]
 add_item('countersunk_screw',4,16,head,out,spacer['path'],54,evidence='Current thirteen-support CAD; manual specifies older nine-support arrangement')
 # The current aluminium Y carriage is tapped: no loose nuts under these screws.
# Large frame recesses identify the sixteen M5 frame joint screws, even across split STEP representations.
frame=next(m for m in meta['meshes'] if 'ALUMINIUM PROFILES' in m['path']);centre=[(frame['bounds'][i]+frame['bounds'][i+3])/2 for i in range(3)]
profile_lines={}
for h in bores:
 if 'ALUMINIUM PROFILES' not in h['path'] or abs(h['radius']-5)>.01:continue
 d,a=canon(h);key=(tuple(round(x,3) for x in d),tuple(round(x,2) for x in a))
 line=profile_lines.setdefault(key,dict(path=frame['path'],axis=d,origin=a,faces=[]))
 line['faces'].append((h['radius'],min(dot(h['start'],d),dot(h['end'],d)),max(dot(h['start'],d),dot(h['end'],d))))
for line in profile_lines.values():
 intervals=sorted((f[1],f[2]) for f in line['faces'] if abs(f[0]-5)<.01)
 clusters=[]
 for lo,hi in intervals:
  if clusters and lo-clusters[-1][1]<3:clusters[-1][1]=max(clusters[-1][1],hi)
  else:clusters.append([lo,hi])
 for lo,hi in clusters:
  a=add(line['origin'],line['axis'],lo);b=add(line['origin'],line['axis'],hi)
  head=a if math.dist(a,centre)<math.dist(b,centre) else b
  out=line['axis'] if head==a else [-x for x in line['axis']]
  add_item('socket_screw',5,25,add(head,out,1),out,line['path'],17 if abs(out[1])>.9 else 22,finish='black')
  add_item('washer',5,1,head,out,line['path'],17)
# Threaded diagonal and cross braces: place M12 nuts against the actual rod ends.
rod_lines={}
for h in bores:
 if h.get('internal',True) or not any('SUPPORT RODS' in n for n in h['path']):continue
 if not 5.5<h['radius']<6.5 or math.dist(h['start'],h['end'])<200:continue
 d,a=canon(h);key=(tuple(round(x,2) for x in d),tuple(round(x,1) for x in a))
 rod_lines[key]=h
for h in rod_lines.values():
 d=unit(sub(h['end'],h['start']));start=h['start'];hits=[]
 for plane in mount_planes:
  n=plane['normal'];parallel=dot(d,n)
  if abs(parallel)<.995:continue
  t=dot(sub(plane['origin'],start),n)/parallel;p=add(start,d,t);bounds=plane['bounds']
  if all(bounds[k]-.5<p[k]<bounds[k+3]+.5 for k in range(3)) and all(abs(t-old[0])>.1 for old in hits):hits.append((t,p,n))
 hits.sort(key=lambda v:v[0]);diagonal=abs(d[2])>.1
 if diagonal:
  # Lower captive nut and locknut; upper captive nut and locknut beneath its support.
  lower=[v for v in hits if 0<v[0]<50];upper=[v for v in hits if v[0]>500]
  assert len(lower)==3 and len(upper)==2
  seats=[lower[1],lower[2],upper[0],upper[1]]
  # A full-height captive nut can protrude slightly below the exported pocket.
  gap=dot(sub(upper[0][1],upper[1][1]),upper[1][2])
  if gap<10:seats[2]=(upper[0][0],add(upper[0][1],upper[1][2],10-gap+.02),upper[1][2])
 else:
  assert len(hits)==8
  seats=[hits[2],hits[3],hits[4],hits[5]]
 for _,p,n in seats:add_item('hex',12,10,p,n,h['path'],29 if diagonal else 34,seat_locked=True,evidence='Nut bearing plane measured in its plastic support, not inferred from rod end')
# Owner confirms M3 countersunk screws in the five conical PSU plastic seats.
for screw in [i for i in items if i['kind']=='socket_screw' and i['diameter']==3 and i['manual_pdf_page']==108]:
 fits=[]
 for cone in countersinks:
  if cone['path'][:-2]!=screw['path'][:-2]:continue
  axis=unit(sub(cone['large']['centre'],cone['small']['centre']));delta=sub(screw['head'],cone['small']['centre']);along=dot(delta,axis)
  if abs(along)<5 and math.dist(delta,[along*v for v in axis])<.02:fits.append(cone)
 if not fits:continue
 cone=fits[0];out=unit(sub(cone['large']['centre'],cone['small']['centre']))
 recess=cone['large']['radius']-screw['diameter']*1.05
 screw.update(kind='countersunk_screw',head=add(cone['large']['centre'],out,-recess),out=out,countersink_mouth=cone['large']['centre'],head_recess_mm=recess,evidence='Owner confirms M3 countersunk; measured conical plastic seat, head recessed to contact its 90-degree cone')
 screw['grip_mm']=max(0,dot(sub(screw['head'],screw['bore_exit']),out))
 if 'TopMount right screw' in screw['path']:
  for seat in nut_seats:
   if 'TopMount' in seat['path'] and seat['floor'] and abs(seat['centre'][0]-screw['head'][0])<.01 and abs(seat['centre'][1]-screw['head'][1])<.01:
    add_item('hex',3,2.4,seat['centre'],seat['normal'],seat['path'],108,seat_locked=True,evidence='Captive nut in measured hex pocket below the PSU top countersunk joint')
# The six PSU casing joints use M4 countersunk screws, not profile nuts.
for cone in countersinks:
 if abs(cone['small']['radius']-2.5)>.01:continue
 out=unit(sub(cone['large']['centre'],cone['small']['centre']))
 add_item('countersunk_screw',4,10,cone['large']['centre'],out,cone['path'],108,psu_casing_mount=True,inlet_face=cone['large']['centre'],evidence='Owner confirms six M4 countersunk PSU casing joints; measured outer conical mouths, hidden length reconstructed')
# Repeated mating surfaces in the source must not produce stacked duplicate fasteners.
merged=[]
for item in items:
 duplicate=None
 for j,old in enumerate(merged):
  if old['kind']!=item['kind'] or old['diameter']!=item['diameter'] or dot(old['out'],item['out'])<.999:continue
  delta=sub(item['head'],old['head']);along=dot(delta,item['out']);perp=add(delta,item['out'],-along)
  if math.sqrt(dot(perp,perp))<.15 and abs(along)<6:duplicate=j;break
 if duplicate is None:merged.append(item)
 elif dot(item['head'],item['out'])>dot(merged[duplicate]['head'],item['out']):merged[duplicate]=item
items=merged
# Owner confirms the two IEC connector screws also have flush M3 countersunk heads.
for screw in items:
 if screw['kind']=='socket_screw' and 'PSU PLUG' in '/'.join(screw['path']).upper():
  mouths=[]
  for bore in bores:
   if bore['path']!=screw['path'] or bore['angle']<6.15 or abs(bore['radius']-screw['diameter']*1.05)>.01:continue
   delta=sub(bore['start'],screw['head']);along=dot(delta,screw['out'])
   if math.dist(delta,[along*v for v in screw['out']])<.02:mouths.extend([bore['start'],bore['end']])
  assert mouths,'IEC screw needs its outer counterbore mouth, not the inner clearance bore'
  face=max(mouths,key=lambda p:dot(p,screw['out']))
  screw.update(kind='countersunk_screw',head=face,inlet_face=face,evidence='Owner confirms M3 countersunk IEC connector screws; head flush with measured outer counterbore mouth')
  screw['grip_mm']=max(0,dot(sub(face,screw['bore_exit']),screw['out']))
# Seven frame members measured in this CAD revision: bounds and longitudinal slot axis.
assert meta['sha256']=='6634f4a7a9c1014429c5d212528d3fabb43f533ad79570fb93ead58270e09f3f'
profile_members=[
 ([-200,-390.67,-331.73,-160,69.33,-311.73],[0,1,0]),
 ([160,-390.67,-331.73,200,69.33,-311.73],[0,1,0]),
 ([-200,-410.67,-331.73,200,-390.67,-311.73],[1,0,0]),
 ([-200,69.33,-331.73,200,89.33,-311.73],[1,0,0]),
 ([-200,-120.67,-311.73,-160,-100.67,238.27],[0,0,1]),
 ([160,-120.67,-311.73,200,-100.67,238.27],[0,0,1]),
 ([-200,-120.67,238.27,200,-100.67,258.27],[1,0,0])]
for item in items:
 if item['kind'] in ('socket_screw','countersunk_screw','hex','nyloc','square','tnut'):
  item['thread_pitch_mm']={2:.4,3:.5,4:.7,5:.8,12:1.75}[item['diameter']]
 if item['kind']=='tnut':
  candidates=[member for member in profile_members if abs(dot(member[1],item['out']))<.01]
  # PSU/box brackets extend away from the upright; their nut still belongs to its vertical slot.
  if -311.73<item['head'][2]<238.27 and abs(item['out'][2])<.01:
   candidates=[member for member in candidates if member[1]==[0,0,1]]
  bounds,axis=min(candidates,key=lambda member:sum(max(member[0][k]-item['head'][k],0,item['head'][k]-member[0][k+3])**2 for k in range(3)))
  item['slot_axis']=axis
  normal_axis=max(range(3),key=lambda k:abs(item['out'][k]))
  surface=bounds[normal_axis] if item['out'][normal_axis]>0 else bounds[normal_axis+3]
  item['head'][normal_axis]=surface+item['out'][normal_axis]*.8
  item['length']=4
  item['profile_bounds']=bounds
  assert item['diameter']==4
  item['profile_nut_type']='2020-M4 roll-in hammerhead'
rejected=[]
for nut in [item for item in items if item['kind']=='tnut']:
 candidates=[]
 for screw in items:
  if screw['kind']!='socket_screw' or screw['path']!=nut['path'] or screw['diameter']!=nut['diameter'] or dot(screw['out'],nut['out'])>-.99:continue
  delta=sub(nut['head'],screw['head']);distance=-dot(delta,screw['out'])
  if math.dist(delta,[-distance*v for v in screw['out']])<.2:candidates.append((distance,screw))
 assert candidates,'Profile nut has no coaxial screw'
 distance,screw=min(candidates,key=lambda pair:abs(pair[0]-pair[1]['length']))
 if 0<=distance<=screw['length']-.5:continue
 if screw['manual_pdf_page']==18 and '2020_20MM (1)' in '/'.join(screw['path']):
  screw['head'],screw['bore_exit']=screw['bore_exit'],screw['head'];screw['out']=[-v for v in screw['out']]
  nut['out']=[-v for v in nut['out']];nut['head']=add(screw['bore_exit'],nut['out'],.8)
  screw['evidence']='Manual page 18 + CAD bracket face; reversed to enter the adjacent profile slot'
 else:
  # Factory PSU casing holes are not frame mounts, despite their similar bore radius.
  assert any('TopMount' in p or 'CoverBody' in p for p in screw['path']),('Unresolved profile mount',screw)
  rejected.extend([nut,screw])
items=[item for item in items if not any(item is rejected_item for rejected_item in rejected)]
# Coaxial mating bores may belong to another STEP component in the same joint.
unpaired=[]
for nut in [i for i in items if i['kind'] in ('hex','square','nyloc') and i['diameter']!=12]:
 if nut.get('seat_locked'):continue
 if any(p in ('X CABLE COVER','Y CABLE COVER') for p in nut['path']):
  # Three pockets intersect the gland opening and therefore have no closed hexagonal wire.
  nut['head'][0]=-181.5219269;nut['out']=[1,0,0];nut['seat_locked']=True
  nut['evidence']='Einsy gland hex pocket bearing plane; closed X pocket and matching clearance bore exits'
  continue
 candidates=[]
 for screw in items:
  if screw['kind'] not in ('socket_screw','countersunk_screw') or screw['diameter']!=nut['diameter'] or dot(screw['out'],nut['out'])>-.99:continue
  delta=sub(nut['head'],screw['head']);distance=-dot(delta,screw['out'])
  if math.dist(delta,[-distance*v for v in screw['out']])<.2:candidates.append((abs(distance-screw['length']),screw))
 if not candidates:unpaired.append(nut);continue
 screw=min(candidates,key=lambda pair:pair[0])[1];inward=[-v for v in screw['out']];exits=[]
 if nut['kind'] in ('hex','nyloc'):
  floors=[]
  for seat in nut_seats:
   if not seat['floor'] or abs(seat['across_flats']-5.5)>.4 or dot(seat['normal'],inward)<.99:continue
   delta=sub(seat['centre'],screw['head']);distance=dot(delta,inward)
   if 0<distance<screw['length'] and math.dist(delta,[distance*v for v in inward])<.15:floors.append((distance,seat))
  if floors:
   _,seat=min(floors,key=lambda p:p[0]);nut['head']=seat['centre'];nut['out']=seat['normal'];nut['seat_locked']=True
   nut['evidence']='Hexagonal pocket floor measured from the CAD planar face';continue
 for (_,axis,origin),faces in all_faces.items():
  if abs(dot(axis,inward))<.999:continue
  delta=sub(origin,screw['head']);along=dot(delta,inward)
  if math.dist(delta,[along*v for v in inward])>.3:continue
  for radius,lo,hi in faces:
   if not screw['diameter']/2-.15<=radius<=screw['diameter']/2+.4:continue
   ends=[dot(sub(add(origin,axis,t),screw['head']),inward) for t in [lo,hi]]
   end=max(ends)
   if nut['length']+.5<end<=screw['length']+.2:exits.append(end)
 if not exits:unpaired.append(nut);continue
 distance=max(exits)-nut['length']
 nut['head']=add(screw['head'],inward,distance);nut['mating_surface']=add(screw['head'],inward,max(exits))
 nut['evidence']='Coaxial measured assembly bore exit, nut inset by its actual height; manual nut type retained'
items=[i for i in items if not any(i is n for n in unpaired)]
unique=[]
for item in items:
 if item['kind'] in ('hex','square','nyloc') and any(i['kind']==item['kind'] and i['diameter']==item['diameter'] and math.dist(i['head'],item['head'])<.2 for i in unique):continue
 unique.append(item)
items=unique
report=dict(source_repository='https://github.com/Vertex3dPrinters/VERTEX-XL',source_revision='cbe6f639d304bb6cec9ca808806a9f62c9663790',
 manual='manual-montaje-xl.pdf',cad_sha256=meta['sha256'],items=items,
 rejected_profile_holes=[dict(path=i['path'],head=i['head'],reason='PSU casing bore cannot reach a frame slot with the specified screw') for i in rejected if i['kind']=='socket_screw'],
 omitted_unpaired_nuts=[dict(path=i['path'],head=i['head'],reason='No measured coaxial mating bore/screw; omitted instead of rendering a floating nut') for i in unpaired],
 notes=['CAD bore axes and positions are measured. Hidden screw lengths/nut placement are visual reconstructions where the manual does not identify the current CAD variant.','The thirteen-support bed, Revo installation and MK4 knob are retained from the user\'s newer printer configuration.','2026-10-25 manual audit: tapped Y carriage has no bed nuts; Noctua uses one M3x14 and the shared duct M3x20; X motor uses three M3x14; unoccupied motor casing/rod bores are not mounting screws; hex/square nut anchors follow mating surfaces and profile nuts sit inside their measured slots.'])
(ROOT/'manual/hardware-placement.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print('hardware',len(items),Counter(i['kind'] for i in items));print(Counter(i['manual_pdf_page'] for i in items))
