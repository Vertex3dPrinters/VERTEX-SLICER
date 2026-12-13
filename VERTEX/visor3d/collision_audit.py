"""Offline triangle intersections in the owner's CAD; never sends printer commands."""
import hashlib
import json
from pathlib import Path
import re
import sys

import numpy as np
from vtkmodules.vtkCommonCore import vtkPoints
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkCommonTransforms import vtkTransform
from vtkmodules.vtkFiltersModeling import vtkCollisionDetectionFilter
from vtkmodules.vtkFiltersSources import vtkCubeSource
from vtkmodules.vtkFiltersCore import vtkTriangleFilter
from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray

ROOT=Path(__file__).resolve().parent


def group(mesh):
    path=('/'.join(mesh['path'])+'/'+mesh['name']).upper()
    if re.search(r'EXTRUSOR MMU2S|MMU2S\+ EXTRUDER|EXTRUDER ASSEMBLY',path):return 'toolhead'
    if 'X AXIS' in path:return 'gantry'
    if 'Y AXIS' in path and re.search(r'/BLOCK(?: \(\d+\))?/',path):return 'bed'
    if re.search(r'VERTEX.*HEATBED|Y CARRIAGE|HEATBED CABLE COVER|Y AXIS.*MOVABLE PARTS',path):return 'bed'
    return 'static'


def part_name(mesh):
    names=[]
    for entry in mesh['path']:
        if entry.startswith('=>') or entry in ('SOLID','COMPOUND'):continue
        entry=re.sub(r':\d+$','',entry)
        if not names or entry!=names[-1]:names.append(entry)
    return ' / '.join(names[-2:])


def transform(group_name,pose,base):
    x,y,z=[pose[k]-base[k] for k in 'xyz']
    return {'toolhead':(x,0,z),'gantry':(0,0,z),'bed':(0,-y,0),'static':(0,0,0)}[group_name]


def intersection(a,b,ta,tb):
    collision=vtkCollisionDetectionFilter()
    for index,(data,translation) in enumerate(((a,ta),(b,tb))):
        placement=vtkTransform();placement.Translate(*translation)
        collision.SetInputData(index,data);collision.SetTransform(index,placement)
    collision.SetCollisionModeToFirstContact();collision.SetBoxTolerance(.01)
    collision.SetCellTolerance(0);collision.SetNumberOfCellsPerNode(2);collision.Update()
    return list(collision.GetContactsOutput().GetPoint(0)) if collision.GetNumberOfContacts() else None


def self_check():
    cube=vtkCubeSource();triangles=vtkTriangleFilter();triangles.SetInputConnection(cube.GetOutputPort());triangles.Update()
    data=triangles.GetOutput()
    assert intersection(data,data,(0,0,0),(.5,0,0)) is not None
    assert intersection(data,data,(0,0,0),(2,0,0)) is None
    assert group({'name':'SOLID','path':['Y AXIS','BLOCK (1)','PART']})=='bed'
    assert transform('bed',dict(x=2,y=3,z=4),dict(x=0,y=0,z=0))==(0,-3,0)


def polydata(mesh,binary):
    p,i=mesh['position'],mesh['index']
    vertices=np.frombuffer(binary,dtype='<f4',offset=p['offset'],count=p['count']).reshape(-1,3)
    indices=np.frombuffer(binary,dtype='<u4',offset=i['offset'],count=i['count'])
    points=vtkPoints();points.SetData(numpy_to_vtk(vertices,deep=True))
    cells=vtkCellArray();cells.SetData(numpy_to_vtkIdTypeArray(np.arange(0,indices.size+1,3,dtype=np.int64),deep=True),numpy_to_vtkIdTypeArray(indices.astype(np.int64),deep=True))
    data=vtkPolyData();data.SetPoints(points);data.SetPolys(cells)
    return data


def main():
    self_check()
    assets=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'assets'
    # shortcut: visual tessellation bounds computation cost; use exact solids before accepting any physical limit.
    model=json.loads((assets/'model.json').read_text());binary=(assets/'model.bin').read_bytes()
    alignment=json.loads((assets/'alignment.json').read_text());base=alignment['export_position']
    assert model['sha256']==alignment['source_sha256']
    meshes=[]
    for mesh in model['meshes']:
        p,i=mesh['position'],mesh['index']
        vertices=np.frombuffer(binary,dtype='<f4',offset=p['offset'],count=p['count']).reshape(-1,3)
        indices=np.frombuffer(binary,dtype='<u4',offset=i['offset'],count=i['count']).reshape(-1,3)
        meshes.append(dict(mesh=mesh,group=group(mesh),data=polydata(mesh,binary)))

    def contacts(pose):
        entries=[];boxes=[];translations=[]
        for item in meshes:
            t=np.array(transform(item['group'],pose,base));translations.append(t)
            boxes.append(np.array(item['mesh']['bounds']).reshape(2,3)+t)
        for i,a in enumerate(meshes):
            for j in range(i+1,len(meshes)):
                b=meshes[j]
                if a['group']==b['group']:continue
                if np.any(np.maximum(boxes[i][0],boxes[j][0])>np.minimum(boxes[i][1],boxes[j][1])+.01):continue
                point=intersection(a['data'],b['data'],translations[i],translations[j])
                if point is not None:
                    entries.append(dict(pair=[i,j],point=point,parts=[part_name(v['mesh']) for v in (a,b)]))
        return entries

    centre=dict(x=150,y=150,z=30)
    print('Checking centre interfaces in visual mesh',flush=True)
    baseline=contacts(centre);ignored={tuple(p['pair']) for p in baseline}
    cases=[('centre','Centro',centre),('x_left','X izquierda',dict(centre,x=0)),('x_right','X derecha',dict(centre,x=302)),
           ('y_min','Y mínimo · cama atrás',dict(centre,y=-8)),('y_max','Y máximo · cama delante',dict(centre,y=307.22)),
           ('z_top','Z arriba',dict(centre,z=425)),('z_bottom','Z hacia cama',dict(centre,z=.15)),
           ('candidate_corner','Estudio CAD anterior X298 / Y300',dict(centre,x=298,y=300))]
    result=dict(source_sha256=model['sha256'],method='Triangle surface intersections on simplified viewer meshes; not swept or solid-volume collision detection',
        physical_registration_verified=False,baseline_pose=centre,baseline_contacts=baseline,
        limitations=['CAD-to-machine registration is provisional','Pairs intersecting at centre are excluded as possible assembly interfaces; their endpoint collisions can be missed',
        'Only sampled endpoint poses; intermediate collisions and contained solids can be missed','Simplification can move surfaces and cause false positives or missed contacts','Cables, tolerances, deformation and missing STEP geometry are not modelled','Results never authorize physical travel'],cases=[])
    for key,label,pose in cases:
        print('Checking',label,flush=True)
        found=[] if key=='centre' else [p for p in contacts(pose) if tuple(p['pair']) not in ignored]
        result['cases'].append(dict(id=key,label=label,pose=pose,contacts=found))
        print(label,len(found),'new triangle intersections',flush=True)
    source=json.loads((assets/'model-source.json').read_text());raw=(assets/'model-source.bin').read_bytes()
    assert source['sha256']==model['sha256']
    original={}
    for case in result['cases']:
        confirmed=[]
        for contact in case['contacts']:
            pair=contact['pair']
            for index in pair:
                if index not in original:
                    mesh=meshes[index]['mesh']
                    entry=next(m for m in source['meshes'] if m['path']==mesh['path'] and m['name']==mesh['name'] and m['color']==mesh['color'])
                    original[index]=polydata(entry,raw)
            a,b=pair
            point=intersection(original[a],original[b],transform(meshes[a]['group'],case['pose'],base),transform(meshes[b]['group'],case['pose'],base))
            if point is not None:
                confirmed.append(dict(contact,point=point,confirmed_on_source_triangles=True))
        case['visual_contacts_rejected']=len(case['contacts'])-len(confirmed)
        case['contacts']=confirmed
    result['method']+='; positive candidates verified on unsimplified source triangles'
    stroke_path=ROOT.parent/'validacion_xl/medicion_stallguard.json'
    if stroke_path.exists():result['physical_strokes']=json.loads(stroke_path.read_text())
    (assets/'collision-check.json').write_text(json.dumps(result,indent=2),encoding='utf-8')


if __name__=='__main__':main()
