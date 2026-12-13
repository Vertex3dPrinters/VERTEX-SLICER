"""Register only the owner's XL CAD against its installed firmware references."""
import array
import json
from pathlib import Path
import sys

root=Path(__file__).resolve().parent
assets=Path(sys.argv[1]) if len(sys.argv)>1 else root/'assets'
model=json.loads((assets/'model-source.json').read_text())
binary=(assets/'model-source.bin').read_bytes()
observations=json.loads((root/'calibration_observations.json').read_text())
candidate=json.loads((root.parent/'firmware_referencia/candidato_3.14.1.json').read_text())
limits=candidate['provisional_limits']
tables=json.loads((root.parent/'validacion_xl/tablas_geometria_binario.json').read_text())
assert len(tables)==1,'Ambiguous installed reference table'
references=list(zip(tables[0]['coordinates'][::2],tables[0]['coordinates'][1::2]))
meshes=model['meshes']
bed=next(m for m in meshes if '/VERTEX XL HEATBED/' in '/'.join(m['path']))
sheet=next(m for m in meshes if '/300x320mm PEI SHEET (1)/' in '/'.join(m['path']))
bed_top=max(m['bounds'][5] for m in meshes if '/VERTEX XL HEATBED/' in '/'.join(m['path']))
sheet_top=max(m['bounds'][5] for m in meshes if '/300x320mm PEI SHEET (1)/' in '/'.join(m['path']))


def vertices(component):
    points=[]
    for mesh in meshes:
        if component not in '/'.join(mesh['path']):continue
        entry=mesh['position'];values=array.array('f')
        values.frombytes(binary[entry['offset']:entry['offset']+entry['count']*4])
        if sys.byteorder!='little':values.byteswap()
        points.extend(zip(values[::3],values[1::3],values[2::3]))
    assert points,f'No geometry for {component}'
    return points


def bottom_centre(points,thickness):
    bottom=min(p[2] for p in points)
    ring=[p for p in points if p[2]<=bottom+thickness]
    return [(min(p[k] for p in ring)+max(p[k] for p in ring))/2 for k in range(2)]+[bottom]


tip=bottom_centre(vertices('/E3D V6 (1)/'),.001)
probe=bottom_centre(vertices('/PINDA Probe (2)/'),1)
probe_offset=[probe[k]-tip[k] for k in range(3)]
points=[(112.2983556,109.2297134,-263.43392),(-112.2498866,109.2247788,-263.43392),
        (-112.3178629,-145.4748541,-263.43392),(112.2977602,-145.4702866,-263.43392)]
transform=bed['placement']
points=[[sum(row[k]*p[k] for k in range(3))+row[3] for row in transform] for p in points]
assert max(abs(p[2]-bed_top) for p in points)<.02,'Bed reference plane changed'
origin=[sum(p[k] for p in points)/4-sum(p[k] for p in references)/4-probe_offset[k] for k in range(2)]+[sheet_top]
offset_matches=abs(probe_offset[0]-23)<.2 and abs(probe_offset[1]-5)<.2
alignment=dict(nozzle_tip_cad=tip,probe_tip_cad=probe,probe_offset_cad_mm=probe_offset,
    bed_origin_cad=origin,bed_top_z=origin[2],export_position=dict(zip('xyz',[tip[k]-origin[k] for k in range(3)])),
    print_area=[limits[k][1] for k in 'XYZ'],candidate_limits=limits,machine_to_world=observations['machine_to_world'],verified_range={},travel_validation_stopped=True,
    bed_reference_centres_cad=points,installed_nozzle_references=references,source_sha256=model['sha256'],
    registration_status='Derived from actual XL CAD and installed firmware; physical registration pending',
    missing_extruder=False,standard_extruder_reference=False,pose_registered=True,physical_registration_verified=False,
    probe_offset_matches_historical_xl=offset_matches,
    note='Only owner XL geometry. Nozzle is the lowest E3D V6 plane; physical registration is pending.')
assert 0<tip[2]-origin[2]<500,'Unexpected CAD nozzle height'
registration=root/'z_stop_registration.json'
if registration.exists():
    measured=json.loads(registration.read_text())
    if measured['source_sha256']!=model['sha256']:
        previous=json.loads((root/'assets/alignment.json').read_text())
        for key,new_value in [('nozzle_tip_cad',tip),('probe_tip_cad',probe),('bed_origin_cad',origin)]:
            assert max(abs(a-b) for a,b in zip(previous[key],new_value))<.01,f'Changed CAD datum: {key}; registration needs review'
        measured=dict(measured,carried_from_sha256=measured['source_sha256'],source_sha256=model['sha256'],
            carry_basis='Nozzle, probe and bed origin match previous CAD within 0.01 mm; no new physical measurement')
    alignment['kinematic_z_offset_mm']=measured['offset_mm']
    alignment['z_stop_registration']=measured
(assets/'alignment.json').write_text(json.dumps(alignment,indent=2),encoding='utf-8')
print(json.dumps(alignment,indent=2))
