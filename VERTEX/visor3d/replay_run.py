"""Reconstruct recorded commands and CAD contact onsets without moving hardware."""
import json
import sys
from pathlib import Path
from collision_audit import intersection, polydata, transform

ROOT=Path(__file__).resolve().parent
assets=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'assets'
report=json.loads((assets/'collision-check.json').read_text())
visual=json.loads((assets/'model.json').read_text())
source=json.loads((assets/'model-source.json').read_text())
raw=(assets/'model-source.bin').read_bytes()
alignment=json.loads((assets/'alignment.json').read_text())
assert report['source_sha256']==source['sha256']==visual['sha256']==alignment['source_sha256']
base=alignment['export_position']
geometries={}


def original(index):
    if index not in geometries:
        mesh=visual['meshes'][index]
        entry=next(m for m in source['meshes'] if m['path']==mesh['path'] and m['name']==mesh['name'] and m['color']==mesh['color'])
        geometries[index]=polydata(entry,raw)
    return geometries[index]


def first_contact(case,axis):
    from collision_audit import group
    def hit(coordinate):
        pose=dict(case['pose'],**{axis:coordinate})
        for contact in case['contacts']:
            a,b=contact['pair']
            point=intersection(original(a),original(b),transform(group(visual['meshes'][a]),pose,base),transform(group(visual['meshes'][b]),pose,base))
            if point is not None:return dict(contact,point=point)
        return None
    high=case['pose'][axis];low=high-32
    assert case['contacts'] and hit(low) is None and hit(high) is not None
    for _ in range(12):
        mid=(low+high)/2
        if hit(mid):high=mid
        else:low=mid
    return dict(case['pose'],**{axis:high}),[hit(high)]


contacts={}
for key,axis in [('x_right','x'),('y_max','y')]:
    case=next(c for c in report['cases'] if c['id']==key)
    pose,points=first_contact(case,axis)
    contacts[key]=dict(pose=pose,contacts=points)
    print(key,pose,flush=True)

# Check the actual upper bracket/bearing interface, independently of the ignored centre pairs.
bearings=[i for i,m in enumerate(visual['meshes']) if '/X AXIS/' in '/'.join(m['path']) and '/BEARINGS/' in '/'.join(m['path'])]
tops=[i for i,m in enumerate(visual['meshes']) if '/V2.2/' in '/'.join(m['path'])]
assert len(bearings)==2 and tops
zcase=dict(pose=dict(x=150,y=150,z=450),contacts=[])
for bearing in bearings:
    for top in tops:
        pose=zcase['pose']
        point=intersection(original(bearing),original(top),transform('gantry',pose,base),(0,0,0))
        if point is not None:zcase['contacts'].append(dict(pair=[bearing,top],point=point,parts=['Puente X · rodamiento Z','Soporte superior Z · V2.2'],confirmed_on_source_triangles=True))
assert zcase['contacts'],'No upper-stop contact found for this STEP; do not invent its registration'
if zcase['contacts']:
    pose,points=first_contact(zcase,'z')
    contacts['z_top']=dict(pose=pose,contacts=points)
    print('z_top CAD contact',pose,flush=True)
    registration=dict(source_sha256=source['sha256'],firmware_upper_stop_z=437.0,cad_upper_stop_z=pose['z'],
        offset_mm=pose['z']-437.0,source='Upper stop observed during M45 Z; installed binary loads 437.0 at flash 0x1e1f6; CAD bearing/bracket contact',
        limitation='Z translation from an observed stop and nominal CAD. Not independent nozzle/steel metrology; XY registration remains provisional.')
    registration_path=ROOT/'z_stop_registration.json' if assets.resolve()==(ROOT/'assets').resolve() else assets/'z_stop_registration.json'
    registration_path.write_text(json.dumps(registration,indent=2))
    alignment['kinematic_z_offset_mm']=registration['offset_mm'];alignment['z_stop_registration']=registration
    (assets/'alignment.json').write_text(json.dumps(alignment,indent=2))

recording=json.loads((ROOT.parent/'validacion_xl/pruebas_fisicas.json').read_text())
frames=[dict(label='Inicio del recorrido registrado',pose=dict(x=150,y=150,z=30),contacts=[],source='recorded command sequence')]
for entry in recording['travel']:
    command=entry['command'];pose=entry['position']['planned']
    key='x_right' if command=='G1 X302 F900' else 'y_max' if command=='G1 Y311 F900' else None
    frame=dict(label=command,pose=pose,contacts=[],source='recorded firmware destination; actual position after lost steps unknown')
    if key:
        frame.update(contacts[key],operator_contact=True,requested_pose=pose,
                     label='CONTACTO OBSERVADO · '+('X derecha' if key=='x_right' else 'cama delante'),
                     source='operator confirmed contact; CAD supplies approximate contact pose, not a measured physical coordinate')
        if key=='x_right':
            for contact in frame['contacts']:contact['point'][2]+=registration['offset_mm']
    frames.append(frame)
if 'z_top' in contacts:
    frames.append(dict(contacts['z_top'],pose=dict(x=150,y=150,z=437),label='TOPE Z OBSERVADO · calibración Z',operator_contact=True,
                      firmware_assigned_z=437,source='operator confirmed upper stop; firmware assigns 437; CAD is translated to match that observed contact, not an independent absolute height measurement'))
assert all(all(isinstance(frame['pose'][axis],(int,float)) for axis in 'xyz') for frame in frames)
report['recorded_replay']=dict(frames=frames,contact_registration=contacts,
    timing='Illustrative playback speed, not original physical timing',
    limitations='Contact events are observed; exact contact coordinates and dynamics were not recorded. CAD contact positions are approximate and do not calibrate firmware limits.')
report['cases']=[case for case in report['cases'] if not case['id'].startswith('observed_')]
for frame in frames:
    if frame.get('operator_contact'):
        key='z_top' if frame.get('firmware_assigned_z') else 'x_right' if 'X derecha' in frame['label'] else 'y_max'
        report['cases'].append(dict(frame,id='observed_'+key,registered_contact=True))
temporary=assets/'collision-check.tmp'
temporary.write_text(json.dumps(report,indent=2),encoding='utf-8');temporary.replace(assets/'collision-check.json')
