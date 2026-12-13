#!/bin/bash
set -euo pipefail

recipe="$(cd "$(dirname "$0")" && pwd -P)"
src="$(cd "${VERTEX_SLICER_SOURCE:-$recipe/../../..}" && pwd -P)"
root="${VERTEX_SLICER_BUILD_ROOT:-/build/linux2986}"
pkg="$root/package"
prefix="${1:-$pkg/opt/vertex-slicer}"
python3 - "$prefix" "$src/VERTEX/visor3d/manual/prueba-laminador.stl" <<'PY'
from configparser import ConfigParser
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import run
from os import environ
import sys
prefix=Path(sys.argv[1])
p=ConfigParser(interpolation=None)
p.optionxform=str
p.read(prefix/'resources/profiles/Vertex.ini',encoding='utf-8-sig')
with TemporaryDirectory(prefix='vertex-linux-test-') as tmp:
    path=Path(tmp)
    sample=Path(sys.argv[2]).resolve(strict=True)
    cases=0
    for model in ('XL','L'):
        for nozzle in ('0.25','0.4','0.6','0.8'):
            printer=f'VERTEX {model} {nozzle} mm'
            profiles=[k for k in p.sections() if k.startswith('print:') and k.endswith(' - '+printer)]
            for profile in profiles:
                materials=[key for key in p.sections() if key.startswith('filament:') and key.endswith(' - '+printer)]
                for preferred in materials:
                    if 'CAPA ' in preferred and float(preferred.split('CAPA ')[1].split(' ')[0])!=float(p[profile]['layer_height']):
                        continue
                    output=path/f'{cases}.gcode'
                    cmd=[str(prefix/'bin/prusa-slicer'),'--datadir',str(path/'config')]
                    for i,key in enumerate(('printer:'+printer,profile,preferred)):
                        ini=path/f'profile{i}.ini'
                        ini.write_text(''.join(f'{k} = {v}\n' for k,v in p[key].items() if k!='alias'),encoding='utf-8')
                        cmd+=['--load',str(ini)]
                    cmd+=['--center','150,150','--export-gcode','--output',str(output),str(sample)]
                    result=run(cmd,capture_output=True,timeout=140,env={**environ,'HOME':str(path)})
                    assert result.returncode==0,(profile,preferred,result.stdout[-1000:],result.stderr[-1000:])
                    text=output.read_text(encoding='utf-8')
                    for key in [f'M862.3 P "{model}"',f'M862.1 P{nozzle} ',f'; max_print_height = {430 if model=="XL" else 230}','prusaslicer_config = end','G1 ']:
                        assert key in text,(profile,preferred,key)
                    cases+=1
    assert cases==96,cases
    print('PASS Linux L and XL export across',cases,'printer, nozzle, layer height and material combinations')
PY
