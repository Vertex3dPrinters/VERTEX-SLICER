"""Archive exact patched upstream and VERTEX sources, excluding credentials/build products."""
import re
import subprocess
import sys
import zipfile
from pathlib import Path

source, vertex, output = map(Path, sys.argv[1:])
workspace = vertex.parent
with zipfile.ZipFile(output, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
    archive.write(workspace / 'LICENSE', 'VERTEX/LICENSE')
    archive.write(workspace / '.github/workflows/vertex-slicer.yml', 'VERTEX/.github/workflows/vertex-slicer.yml')
    tracked = subprocess.check_output(['git', '-C', str(source), 'ls-files', '-z']).decode().split('\0')
    for name in tracked + ['VERTEX-BRANDING.json']:
        if name and (source / name).is_file():
            archive.write(source / name, 'PrusaSlicer/' + name)
    for name in ('Vertex.ini', 'Vertex.idx'):
        archive.write(source / 'resources/profiles' / name, 'PrusaSlicer/resources/profiles/' + name)
    for file in (source / 'resources/profiles/Vertex').rglob('*'):
        if file.is_file():
            archive.write(file, 'PrusaSlicer/' + file.relative_to(source).as_posix())
    for file in (vertex / 'reference').rglob('*'):
        if file.is_file():
            archive.write(file, 'VERTEX/vertex_slicer/' + file.relative_to(vertex).as_posix())
    for file in (vertex / 'icon_tool').rglob('*'):
        if file.is_file():
            archive.write(file, 'VERTEX/vertex_slicer/' + file.relative_to(vertex).as_posix())
    archive.write(source / 'resources/web/vertex_viewer_error.html', 'PrusaSlicer/resources/web/vertex_viewer_error.html')
    for file in vertex.iterdir():
        if file.is_file() and not re.search(r'(?:3[.-]|3_)',file.name) and file.suffix in ('.py', '.ps1', '.cs', '.md', '.txt'):
            archive.write(file, 'VERTEX/vertex_slicer/' + file.name)
    installer = workspace / 'perfiles_prusaslicer/instalador'
    for file in installer.iterdir():
        if file.is_file() and file.suffix in ('.cs', '.ps1', '.py', '.txt', '.png', '.ico'):
            archive.write(file, 'VERTEX/perfiles_prusaslicer/instalador/' + file.name)
    for file in (workspace / 'perfiles_prusaslicer/nuevos_rapidos').rglob('*'):
        group=file.relative_to(workspace/'perfiles_prusaslicer/nuevos_rapidos').parts[0]
        if file.is_file() and group in ('assets','printer','filament','print') and file.suffix.lower() in ('.ini','.svg','.stl','.png'):
            data=file.read_bytes()
            if file.suffix=='.ini':data=re.sub(rb'(?m)^(bed_custom_(?:model|texture) = )[A-Za-z]:[^\r\n]*[\\/](vertex_xl(?:_bed\.stl|\.svg))(\r?)$',rb'\1assets/\2\3',data)
            archive.writestr('VERTEX/'+file.relative_to(workspace).as_posix(),data)
    viewer = workspace / 'visor3d'
    for file in viewer.iterdir():
        if file.is_file() and not file.name.startswith('.') and (file.suffix in ('.py', '.js', '.mjs', '.html', '.css') or file.name in ('package.json', 'package-lock.json', 'MK404-COPYING')):
            archive.write(file, 'VERTEX/visor3d/' + file.name)
    for name in ('model.json', 'model.bin', 'alignment.json', 'collision-check.json', 'vertex-xl-logo.png',
                 'vertex-xl-sheet.svg', 'vertex-l-logo.svg', 'vertex-l-sheet.svg', 'vertex-l-wordmark.svg', 'extruder-motor-front.png', 'lcd-font.json', 'lcd-font-NOTICE.txt',
                 'MK404-LICENSE.txt', 'MK4-knob-GPL-2.0.txt', 'MK4-knob-NOTICE.txt'):
        archive.write(viewer / 'assets' / name, 'VERTEX/visor3d/assets/' + name)
    archive.write(viewer / 'manual/prueba-laminador.stl', 'VERTEX/visor3d/manual/prueba-laminador.stl')
print(output)
