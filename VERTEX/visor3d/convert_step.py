"""Convert the complete STEP assembly with native OpenCascade; output millimetres."""
import array
import hashlib
import json
import math
import re
from pathlib import Path
import sys

from OCP.BRep import BRep_Tool
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.BinXCAFDrivers import BinXCAFDrivers
from OCP.IFSelect import IFSelect_RetDone
from OCP.STEPCAFControl import STEPCAFControl_Reader
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDataStd import TDataStd_Name
from OCP.TDF import TDF_Label
from OCP.collections import Sequence_TDF_Label as TDF_LabelSequence
from OCP.TDocStd import TDocStd_Document
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
from OCP.TopExp import TopExp_Explorer
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS, TopoDS_Iterator
from OCP.XCAFPrs import XCAFPrs
from OCP.collections import IndexedDataMap_TopoDS_Shape_XCAFPrs_Style_TopTools_ShapeMapHasher as XCAFPrs_IndexedDataMapOfShapeStyle
from OCP.XCAFDoc import XCAFDoc_DocumentTool
from OCP.XCAFDoc import XCAFDoc_ColorSurf, XCAFDoc_ColorGen
from OCP.Quantity import Quantity_Color
from OCP.XCAFApp import XCAFApp_Application
from OCP.PCDM import PCDM_SS_OK, PCDM_RS_OK


def name(label):
    attr = TDataStd_Name()
    return attr.Get().ToExtString() if label.FindAttribute(TDataStd_Name.GetID_s(), attr) else ''


def main(source, output=None):
    source = Path(source)
    output = Path(output) if output else Path(__file__).parent / 'assets'
    output.mkdir(exist_ok=True)
    document = TDocStd_Document(TCollection_ExtendedString('BinXCAF'))
    application = XCAFApp_Application.GetApplication_s()
    BinXCAFDrivers.DefineFormat_s(application)
    reader = STEPCAFControl_Reader()
    reader.SetNameMode(True)
    reader.SetColorMode(True)
    # Fusion exported separate geometry representations that OCCT leaves empty in assemblies.
    data = source.read_bytes()
    entities = {int(m[1]): m[2] for m in re.finditer(rb'^#(\d+)=(.*?);\r?$', data, re.M | re.S)}
    replacements = {}
    for number, body in entities.items():
        link = re.fullmatch(rb"SHAPE_REPRESENTATION_RELATIONSHIP\('SRR','None',#(\d+),#(\d+)\)", body)
        if not link:
            continue
        parent, geometry = map(int, link.groups())
        advanced = re.fullmatch(rb"ADVANCED_BREP_SHAPE_REPRESENTATION\('',\((.*?)\),\s*#(\d+)\)", entities[geometry], re.S)
        basic = re.fullmatch(rb"SHAPE_REPRESENTATION\('',\((.*?)\),\s*#(\d+)\)", entities[parent], re.S)
        assert advanced and basic and advanced[2] == basic[2], f'Unexpected representation link {parent}: {entities[parent]!r}; {geometry}: {entities[geometry]!r}'
        replacements[parent] = b"ADVANCED_BREP_SHAPE_REPRESENTATION('',("+basic[1]+b','+advanced[1]+b'),#'+basic[2]+b')'
    resolved = output / 'assembly-resolved.step'
    resolved.write_bytes(re.sub(rb'^#(\d+)=(.*?);\r?$', lambda m: b'#'+m[1]+b'='+replacements.get(int(m[1]),m[2])+b';', data, flags=re.M|re.S))
    print(f'Resolved {len(replacements)} split geometry representations', flush=True)
    cache = output / (hashlib.sha256(data).hexdigest()[:16]+'.xbf')
    if cache.exists():
        assert application.Open(TCollection_ExtendedString(str(cache.resolve())), document) == PCDM_RS_OK
        document = application.GetDocument(application.NbDocuments())
        print('Loaded native assembly cache', flush=True)
    else:
        assert reader.ReadFile(str(resolved)) == IFSelect_RetDone, 'Cannot read STEP'
        print('STEP read; transferring assembly', flush=True)
        assert reader.Transfer(document), 'Cannot transfer STEP assembly'
        assert application.SaveAs(document, TCollection_ExtendedString(str(cache.resolve()))) == PCDM_SS_OK
    print('Assembly transferred; tessellating', flush=True)
    tool = XCAFDoc_DocumentTool.ShapeTool_s(document.Main())
    colors = XCAFDoc_DocumentTool.ColorTool_s(document.Main())

    def color_of(subject, fallback):
        color = Quantity_Color()
        for kind in (XCAFDoc_ColorSurf, XCAFDoc_ColorGen):
            found = colors.GetColor_s(subject, kind, color) if isinstance(subject, TDF_Label) else colors.GetColor(subject, kind, color)
            if found:
                return (color.Red(), color.Green(), color.Blue())
        return fallback
    roots = TDF_LabelSequence()
    tool.GetFreeShapes(roots)
    meshes, chunks, empty, omitted = [], [], [], []
    offset = 0

    def append(values, code):
        nonlocal offset
        packed = array.array(code, values)
        if sys.byteorder != 'little':
            packed.byteswap()
        chunk = packed.tobytes()
        result = {'offset': offset, 'count': len(packed)}
        chunks.append(chunk)
        offset += len(chunk)
        return result

    def walk(label, location, parents, inherited=None):
        path = parents + [name(label)]
        inherited = color_of(label, inherited)
        if tool.IsReference_s(label):
            target = TDF_Label()
            assert tool.GetReferredShape_s(label, target)
            walk(target, location.Multiplied(tool.GetLocation_s(label)), path, inherited)
            return
        if tool.IsAssembly_s(label):
            children = TDF_LabelSequence()
            tool.GetComponents_s(label, children)
            for i in range(1, children.Length()+1):
                walk(children.Value(i), location, path, inherited)
            return
        shape = tool.GetShape_s(label)
        if shape.IsNull():
            return
        print('Meshing: '+ '/'.join(path), flush=True)
        BRepMesh_IncrementalMesh(shape, 0.7, False, 0.45, False)
        styles = XCAFPrs_IndexedDataMapOfShapeStyle()
        XCAFPrs.CollectStyleSettings_s(label, TopLoc_Location(), styles)

        def colored_faces(part, parent_color):
            # Colors may belong to a nested solid or shell, rather than its faces.
            color = color_of(part, parent_color)
            if styles.Contains(part):
                style = styles.FindFromKey(part)
                if style.IsSetColorSurf():
                    rgb = style.GetColorSurf()
                    color = (rgb.Red(), rgb.Green(), rgb.Blue())
            if part.ShapeType() == TopAbs_FACE:
                yield TopoDS.Face(part), color
            else:
                children = TopoDS_Iterator(part)
                while children.More():
                    yield from colored_faces(children.Value(), color)
                    children.Next()

        batches = {}
        for face, color in colored_faces(shape, inherited):
            color = color if color is not None else (0.59, 0.62, 0.64)
            positions, indices = batches.setdefault(color, ([], []))
            placement = TopLoc_Location()
            triangle = BRep_Tool.Triangulation_s(face, placement)
            if triangle is None:
                omitted.append(path)
                continue
            first = len(positions)//3
            for i in range(1, triangle.NbNodes()+1):
                p = triangle.Node(i).Transformed(placement.Transformation()).Transformed(location.Transformation())
                positions.extend((p.X(), p.Y(), p.Z()))
            for i in range(1, triangle.NbTriangles()+1):
                a, b, c = triangle.Triangle(i).Get()
                if face.Orientation() == TopAbs_REVERSED:
                    b, c = c, b
                indices.extend((first+a-1, first+b-1, first+c-1))
        if not any(p for p,i in batches.values()):
            empty.append(path)
            print(f'Empty assembly placeholder: {path}', flush=True)
            return
        transformation = location.Transformation()
        placement = [[transformation.Value(i,j) for j in range(1,5)] for i in range(1,4)]
        for color, (positions, indices) in batches.items():
            if not positions: continue
            assert indices and all(map(math.isfinite, positions)), f'Invalid geometry: {path}'
            bounds = [min(positions[k::3]) for k in range(3)] + [max(positions[k::3]) for k in range(3)]
            meshes.append({'name': name(label), 'path': path, 'bounds': bounds, 'color': color, 'placement': placement,
                           'position': append(positions, 'f'), 'normal': None, 'index': append(indices, 'I')})
        if len(meshes) % 50 == 0:
            print(f'{len(meshes)} parts; {offset//1048576} MiB', flush=True)

    for i in range(1, roots.Length()+1):
        walk(roots.Value(i), TopLoc_Location(), [])
    assert len(meshes) > 20 and offset > 100000, 'Invalid model'
    (output/'model-source.bin').write_bytes(b''.join(chunks))
    (output/'model-source.json').write_text(json.dumps({'source': source.name, 'sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
        'units': 'mm', 'bytes': offset, 'meshes': meshes, 'empty_assembly_placeholders': empty,
        'unmeshed_faces': omitted,
        'color_resolution': 'XCAF styles with nested solid/shell/face inheritance',
        'tessellation': {'linearDeflectionMm': .7, 'angularDeflection': .45}}), encoding='utf-8')
    print(f'Complete: {len(meshes)} parts; {offset//1048576} MiB', flush=True)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2] if len(sys.argv)>2 else None)

