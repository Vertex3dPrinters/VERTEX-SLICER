"""Separate rotating CAD solids; preserve static housings and the original export."""
import copy,json,math,shutil,struct
from collections import defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parent/'assets'
backup=ROOT/'pre-mechanisms-6634f4a7'
if not backup.exists():
    backup.mkdir()
    for name in ('model.json','model.bin'):shutil.copy2(ROOT/name,backup/name)
meta=json.loads((backup/'model.json').read_text(encoding='utf-8'))
assert meta['sha256']=='6634f4a7a9c1014429c5d212528d3fabb43f533ad79570fb93ead58270e09f3f','Review mechanism pivots after a CAD revision'
original=(backup/'model.bin').read_bytes();binary=bytearray(original)
def vertices(mesh):
    return list(struct.iter_unpack('<fff',original[mesh['position']['offset']:mesh['position']['offset']+mesh['position']['count']*4]))
def components(mesh):
    points=vertices(mesh);indices=struct.unpack_from('<'+'I'*mesh['index']['count'],original,mesh['index']['offset'])
    parent=list(range(len(points)));known={}
    def find(i):
        while parent[i]!=i:parent[i]=parent[parent[i]];i=parent[i]
        return i
    def join(a,b):parent[find(a)]=find(b)
    for i,p in enumerate(points):
        key=tuple(round(v,3) for v in p)
        if key in known:join(i,known[key])
        else:known[key]=i
    for i in range(0,len(indices),3):join(indices[i],indices[i+1]);join(indices[i],indices[i+2])
    groups=defaultdict(list)
    for i in range(0,len(indices),3):groups[find(indices[i])].extend(indices[i:i+3])
    return points,sorted(groups.values(),key=len,reverse=True)
def store(values,fmt):
    while len(binary)%4:binary.append(0)
    offset=len(binary);binary.extend(struct.pack('<'+fmt*len(values),*values));return dict(offset=offset,count=len(values))
def subset(mesh,points,indices):
    ids=sorted(set(indices));mapping={old:i for i,old in enumerate(ids)};p=[points[i] for i in ids]
    result=copy.deepcopy(mesh)
    result['position']=store([v for row in p for v in row],'f')
    if mesh.get('normal'):
        normals=struct.unpack_from('<'+'f'*mesh['normal']['count'],original,mesh['normal']['offset'])
        result['normal']=store([normals[3*i+k] for i in ids for k in range(3)],'f')
    result['index']=store([mapping[i] for i in indices],'I')
    result['bounds']=[min(row[k] for row in p) for k in range(3)]+[max(row[k] for row in p) for k in range(3)]
    return result
def centre(mesh):return [(mesh['bounds'][i]+mesh['bounds'][i+3])/2 for i in range(3)]
result=[]
for i,mesh in enumerate(meta['meshes']):
    if i in (78,84,163,173):
        points,groups=components(mesh)
        for j,indices in enumerate(groups):
            part=subset(mesh,points,indices)
            if j==0:
                if i in (78,84):
                    assert part['bounds'][5]-part['bounds'][2]>500
                    part['mechanism']=dict(id='z_right' if i==78 else 'z_left',kind='rotate',drive='z',axis=[0,0,1],pivot=centre(part),sign=-1)
                elif i==163:
                    part['mechanism']=dict(id='extruder_idler',kind='rotate',drive='e',axis=[0,1,0],pivot=centre(part),sign=-1)
                else:
                    t=mesh['placement']
                    part['mechanism']=dict(id='print_fan',kind='fan',drive='print',axis=[-t[k][1] for k in range(3)],pivot=[t[k][3] for k in range(3)],sign=1)
            result.append(part)
    else:
        part=copy.deepcopy(mesh)
        if i in (20,23,143,148):
            part['mechanism']=dict(id={20:'y_idler',23:'y_motor',143:'x_motor',148:'x_idler'}[i],kind='rotate',
                drive='y' if i in (20,23) else 'x',axis=[1,0,0] if i in (20,23) else [0,1,0],pivot=centre(part),sign=1)
            if i in (20,148):part['mechanism']['radius']=9
        elif i in (26,150):
            b=mesh['bounds'];x=i==150
            part['mechanism']=dict(id='x_belt' if x else 'y_belt',kind='belt',drive='x' if x else 'y',axis=[0,1,0] if x else [1,0,0],
                low=b[0 if x else 1]+(b[5]-b[2])/2,high=b[3 if x else 4]-(b[5]-b[2])/2,
                radius=(b[5]-b[2])/2,level=(b[2]+b[5])/2,lateral=(b[1]+b[4])/2 if x else (b[0]+b[3])/2,width=6,pitch=2)
        result.append(part)
meta.update(meshes=result,bytes=len(binary),mechanisms=dict(version=1,full_steps_per_turn=200,microsteps=[16,16,16,32],
    nominal_steps_per_mm=[100,100,400,280],noctua=dict(center=[-178.7,-175.74,51.5],axis=[1,0,0],radius=16.8,blades=7),
    extruder_drive_center=[-154.514343,-168.57,94.93],basis='CAD solids, M503/M350 motor settings and executed-step USB telemetry; shaft absolute phase is not measured'))
assert sum(1 for m in result if m.get('mechanism',{}).get('kind')=='belt')==2
assert sum(1 for m in result if m.get('mechanism',{}).get('drive')=='z')==2
(ROOT/'model.bin.tmp').write_bytes(binary);(ROOT/'model.json.tmp').write_text(json.dumps(meta),encoding='utf-8')
(ROOT/'model.bin.tmp').replace(ROOT/'model.bin');(ROOT/'model.json.tmp').replace(ROOT/'model.json')
print(json.dumps(dict(meshes=len(result),bytes=len(binary),animated=[m['mechanism']['id'] for m in result if 'mechanism' in m])))
