"""Verify the shipped app from the disk image on its own architecture."""
from configparser import ConfigParser
import hashlib
import json
import os
from pathlib import Path
import plistlib
import subprocess as sp
import sys
import tempfile
import time
from urllib.request import urlopen

image = Path(sys.argv[1]).resolve(strict=True)
root = Path(os.environ.get('VERTEX_SLICER_SOURCE', Path(__file__).resolve().parents[3]))
sample = root / 'VERTEX/visor3d/manual/prueba-laminador.stl'
with tempfile.TemporaryDirectory(prefix='vertex-macos-') as name:
    folder = Path(name)
    mount = folder / 'image'
    mount.mkdir()
    sp.run(['hdiutil', 'attach', '-readonly', '-nobrowse', '-mountpoint', mount, image],check=True)
    try:
        app = folder / 'VERTEX SLICER.app'
        sp.run(['ditto', mount / app.name, app], check=True)
    finally:
        sp.run(['hdiutil', 'detach', mount], check=True)
    sp.run(['codesign', '--verify', '--deep', '--strict', app], check=True)

    info = plistlib.loads((app / 'Contents/Info.plist').read_bytes())
    assert info['CFBundleIdentifier'] == 'org.vertex3d.slicer'
    assert info['CFBundleVersion'] == '2.9.8.6'
    resources = app / 'Contents/Resources'
    assert (resources / info['CFBundleIconFile']).stat().st_size > 10_000
    catalog = ConfigParser(interpolation=None)
    catalog.optionxform = str
    catalog.read(resources/'profiles/Vertex.ini', encoding='utf-8-sig')
    bindir = app / 'Contents/MacOS'
    engine = bindir / info['CFBundleExecutable']
    runtime = resources / 'vertex-runtime'
    python = runtime / 'python/bin/python3'
    avrdude = runtime / 'avrdude-slic3r'
    assert hashlib.sha256(avrdude.read_bytes()).hexdigest() == (runtime/'programmer.sha256').read_text().strip()
    for binary in (engine, avrdude, python.resolve()):
        arch = sp.check_output(['lipo', '-archs', binary], text=True).strip()
        assert arch == os.uname().machine, (binary.name, arch)
    for binary in (avrdude, python.resolve()):
        sp.run(['codesign', '--verify', '--strict', binary], check=True)
    libs = sp.check_output(['otool', '-L', engine], text=True)
    assert '/Cellar/' not in libs and '/deps-prefix/' not in libs and '/opt/homebrew/' not in libs, libs

    env = {**os.environ, 'HOME': str(folder), 'VERTEX_VIEWER_LANGUAGE': 'pl_PL',
           'PYTHONPATH': str(runtime/'site-packages'), 'PYTHONDONTWRITEBYTECODE': '1'}
    first = sp.run([avrdude, '-?'], capture_output=True, timeout=10)
    assert first.returncode in (0, 1) and b'avrdude' in (first.stdout + first.stderr).lower()
    check = """
from types import SimpleNamespace
from unittest.mock import patch
import firmware_update as fw
port='/dev/cu.usbmodemVERTEX'
device=SimpleNamespace(device=port,vid=0x2c99,pid=25,serial_number='test',location='2-1',description='VERTEX XL')
with patch.object(fw.list_ports,'comports',return_value=[device]):
    assert fw.usb(port)[0]==port
    try: fw.usb('/dev/cu.another')
    except ValueError: pass
    else: raise AssertionError('Unknown port accepted')
print('PASS macOS USB identity and native programmer without writing to a printer')
"""
    sp.run([python, '-c', check], cwd=runtime/'visor3d', env=env, check=True, timeout=30)

    cases = 0
    for model in ('XL','L'):
        for nozzle in ('0.25','0.4','0.6','0.8'):
            printer = f'VERTEX {model} {nozzle} mm'
            for profile in (k for k in catalog if k.startswith('print:') and k.endswith(' - '+printer)):
                for material in (k for k in catalog if k.startswith('filament:') and k.endswith(' - '+printer)):
                    if 'CAPA ' in material and float(material.split('CAPA ')[1].split(' ')[0]) != float(catalog[profile]['layer_height']):
                        continue
                    args = [engine,'--datadir',folder/'profiles']
                    for n,key in enumerate(('printer:'+printer,profile,material)):
                        ini = folder/f'test-{n}.ini'
                        ini.write_text(''.join(f'{k} = {v}\n' for k,v in catalog[key].items() if k != 'alias'), encoding='utf-8')
                        args += ['--load',ini]
                    out = folder/'result.gcode'
                    out.unlink(missing_ok=True)
                    args += ['--center','150,150','--export-gcode','--output',out,sample]
                    r = sp.run(args,env=env,capture_output=True,timeout=140)
                    assert r.returncode == 0, (profile,material,r.stdout[-800:],r.stderr[-800:])
                    gcode = out.read_text(encoding='utf-8')
                    for marker in (f'M862.3 P "{model}"',f'M862.1 P{nozzle} ','prusaslicer_config = end'):
                        assert marker in gcode, (profile,material,marker)
                    cases += 1
    assert cases == 96, cases
    print('PASS 96 slicing combinations for VERTEX L and XL')

    with (folder/'viewer-stderr.log').open('wb') as log:
        proc = sp.Popen([bindir/'vertex-viewer','--start-viewer'],env=env,stdout=log,stderr=log)
        try:
            base = 'http://127.0.0.1:8765'
            for attempt in range(40):
                try:
                    state = json.load(urlopen(base+'/api/state',timeout=1))
                    break
                except OSError:
                    if proc.poll() is not None:
                        raise RuntimeError((folder/'Library/Caches/Vertex3dPrinters/Viewer/viewer.log').read_text(errors='replace'))
                    time.sleep(.25)
            else:
                raise RuntimeError('The installed viewer did not start.')
            assert state['application']=='vertex-xl-local-viewer' and not state['usb_connected']
            assert 'locale.js' in urlopen(base+'/?printer=XL&lang=pl',timeout=10).read().decode()
            assert 'Sprawdź aktualizacje firmware' in urlopen(base+'/locale_strings.js',timeout=10).read().decode()
            assert json.load(urlopen(base+'/api/firmware',timeout=10))['phase']=='offline'
        finally:
            proc.terminate()
            proc.wait(timeout=10)
    print('PASS disk image, executable, bundled viewer and offline firmware status.')
