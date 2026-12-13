"""Bound browser mesh cost using only the owner-provided XL geometry."""
import hashlib
import json
from pathlib import Path
import sys
from collections import defaultdict

import numpy as np
from vtkmodules.vtkCommonCore import vtkPoints
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkFiltersCore import vtkQuadricDecimation, vtkAppendPolyData, vtkImplicitPolyDataDistance
from vtkmodules.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy
from collision_audit import group, polydata

root = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).resolve().parent/'assets'
model = json.loads((root/'model-source.json').read_text())
binary = (root/'model-source.bin').read_bytes()
alignment = json.loads((root/'alignment.json').read_text())
meshes, chunks, seen = [], [], {}
removed_presentations=[]
offset = 0


def arrays(mesh):
    p,i=mesh['position'],mesh['index']
    return (np.frombuffer(binary,dtype='<f4',count=p['count'],offset=p['offset']),
            np.frombuffer(binary,dtype='<u4',count=i['count'],offset=i['offset']))


# Unstyled compound copies can also duplicate a set of separately colored solids.
components=defaultdict(list)
for mesh in model['meshes']:components[tuple(mesh['path'][:-2])].append(mesh)
unstyled_copies=set()
composite_checks=[]
for path,parts in components.items():
    plain=[m for m in parts if m['color']==[.59,.62,.64]]
    colored={}
    for mesh in parts:
        if mesh['color']==[.59,.62,.64]:continue
        v,i=arrays(mesh);colored.setdefault(hashlib.sha256(v.tobytes()+i.tobytes()).digest(),mesh)
    if not plain or not colored:continue
    def geometry(mesh):
        v,i=arrays(mesh);points=v.reshape(-1,3);tri=points[i.reshape(-1,3)].astype(np.float64)
        area=np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1).sum()/2
        return points,float(area)
    data=[geometry(m) for m in colored.values()]
    color_points=np.concatenate([v for v,a in data]);color_area=sum(a for v,a in data)
    color_keys=np.unique(np.rint(color_points*1000).astype(np.int64),axis=0)
    for mesh in plain:
        points,area=geometry(mesh)
        if not np.isclose(area,color_area,rtol=1e-5,atol=.001):continue
        keys=np.unique(np.rint(points*1000).astype(np.int64),axis=0)
        equivalent=np.array_equal(keys,color_keys)
        method='same vertices at 0.001 mm and same surface area'
        if not equivalent and np.allclose(points.min(axis=0),color_points.min(axis=0),atol=.001,rtol=0) and np.allclose(points.max(axis=0),color_points.max(axis=0),atol=.001,rtol=0):
            # Some PCB faces have extra tessellation vertices; verify both surfaces.
            merge=vtkAppendPolyData()
            for part in colored.values():merge.AddInputData(polydata(part,binary))
            merge.Update();to_color=vtkImplicitPolyDataDistance();to_color.SetInput(merge.GetOutput())
            to_plain=vtkImplicitPolyDataDistance();to_plain.SetInput(polydata(mesh,binary))
            equivalent=all(abs(to_color.EvaluateFunction(p))<.01 for p in points) and all(abs(to_plain.EvaluateFunction(p))<.01 for p in color_points)
            method='bidirectional surface distance below 0.01 mm and same surface area'
        if equivalent:
            unstyled_copies.add(id(mesh));composite_checks.append(dict(path=mesh['path'],method=method))
print('Verified unstyled duplicate presentations:',len(unstyled_copies),flush=True)


def emit(mesh, vertices, indices):
    global offset
    digest = hashlib.sha256(vertices.tobytes()+indices.tobytes()+group(mesh).encode()).digest()
    if digest in seen:
        removed_presentations.append(dict(path=mesh['path'],color=mesh['color'],kept_color=seen[digest]['color']))
        return
    seen[digest]=mesh
    original = len(indices)//3
    # Decimation erases the real helix of the integrated Z motor lead screws.
    preserve_threads = 'Z MOTORS' in '/'.join(mesh['path']) and original > 100000
    if original > 8000 and not preserve_threads:
        points = vtkPoints(); points.SetData(numpy_to_vtk(vertices.reshape(-1,3),deep=True))
        cells = np.column_stack((np.full(original,3,dtype=np.int64),indices.reshape(-1,3))).ravel()
        polygons = vtkCellArray(); polygons.SetCells(original,numpy_to_vtkIdTypeArray(cells,deep=True))
        geometry = vtkPolyData(); geometry.SetPoints(points); geometry.SetPolys(polygons)
        simplify = vtkQuadricDecimation(); simplify.SetInputData(geometry)
        simplify.SetTargetReduction(1-8000/original); simplify.VolumePreservationOn(); simplify.Update()
        result = simplify.GetOutput()
        vertices = vtk_to_numpy(result.GetPoints().GetData()).astype('<f4').ravel()
        indices = vtk_to_numpy(result.GetPolys().GetConnectivityArray()).astype('<u4')
    assert len(indices)>0 and len(indices)%3==0 and np.isfinite(vertices).all()
    assert indices.max()<len(vertices)//3
    mesh = dict(mesh, normal=None, source_triangles=original, precision_surface=preserve_threads)
    assert not preserve_threads or len(indices)//3 == original
    for key,values in [('position',vertices.astype('<f4')),('index',indices.astype('<u4'))]:
        data=values.tobytes(); mesh[key]={'offset':offset,'count':values.size}; chunks.append(data); offset+=len(data)
    mesh['bounds'] = vertices.reshape(-1,3).min(axis=0).tolist()+vertices.reshape(-1,3).max(axis=0).tolist()
    meshes.append(mesh)


# Fusion can export an unstyled copy before the same colored BREP representation.
for mesh in sorted(model['meshes'],key=lambda mesh:mesh['color']==[.59,.62,.64]):
    if id(mesh) in unstyled_copies:continue
    p,i=mesh['position'],mesh['index']
    emit(mesh,np.frombuffer(binary,dtype='<f4',count=p['count'],offset=p['offset']),
         np.frombuffer(binary,dtype='<u4',count=i['count'],offset=i['offset']))

model.update(meshes=meshes,bytes=offset,visual_triangle_cap_per_mesh=8000,
    coincident_presentations_removed=removed_presentations,
    unstyled_composite_copies_removed=composite_checks,
    duplicate_color_policy='Prefer explicit STEP color over unstyled coincident BREP; preserve moving groups')
(root/'model.bin').write_bytes(b''.join(chunks))
(root/'model.json').write_text(json.dumps(model),encoding='utf-8')
assert not any('MK404' in '/'.join(m['path']) for m in meshes), 'Reference geometry is not permitted'
(root/'alignment.json').write_text(json.dumps(alignment,indent=2),encoding='utf-8')
print(len(meshes),'meshes;',sum(m['index']['count']//3 for m in meshes),'triangles;',offset//1048576,'MiB')
