"""Assemble the VERTEX viewer beside an already compiled native binary."""
import argparse
import hashlib
import shutil
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

here = Path(__file__).resolve().parent
workspace = here.parent.parent
viewer = workspace / 'visor3d'
installer = workspace / 'perfiles_prusaslicer/instalador'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('bin', type=Path, help='Linux bin or VERTEX app Contents/MacOS')
parser.add_argument('programmer', type=Path, help='avrdude-slic3r from the same native build')
parser.add_argument('--python', type=Path, help='Relocatable macOS Python runtime with bin/python3')
parser.add_argument('--vendor-zip', type=Path, default=installer / 'dist/viewer.zip')
args = parser.parse_args()
bin_dir = args.bin.resolve(strict=True)
runtime = bin_dir / 'vertex-runtime'
runtime.mkdir()
with ZipFile(args.vendor_zip) as archive:
    for entry in archive.infolist():
        name = PurePosixPath(entry.filename)
        if name.parts[0] != 'visor3d' or '..' in name.parts or name.is_absolute():
            continue
        if entry.is_dir():
            continue
        target = runtime.joinpath(*name.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        source = viewer.joinpath(*name.parts[1:])
        if 'node_modules' not in name.parts and source.is_file():
            shutil.copyfile(source, target)
        else:
            target.write_bytes(archive.read(entry))
for name in ('firmware.js', 'firmware_update.py', 'locale.js', 'locale_strings.js'):
    source = viewer / name
    if source.is_file():
        shutil.copyfile(source, runtime / 'visor3d' / name)
    if not (runtime / 'visor3d' / name).is_file():
        raise ValueError(f'The viewer archive is missing {name}.')
with ZipFile(args.vendor_zip) as archive:
    for entry in archive.infolist():
        name = PurePosixPath(entry.filename)
        if entry.is_dir() or len(name.parts) < 3 or name.parts[0] != 'python' or name.is_absolute() or '..' in name.parts:
            continue
        if not (name.parts[1] == 'serial' or name.parts[1].startswith('pyserial-')):
            continue
        target = runtime.joinpath('site-packages', *name.parts[1:])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(archive.read(entry))
if not (runtime / 'site-packages/serial/__init__.py').is_file():
    raise ValueError('The viewer archive does not contain pySerial.')
if args.python:
    if not (args.python / 'bin/python3').is_file():
        raise ValueError('The macOS bundle requires a relocatable Python 3 interpreter.')
    shutil.copytree(args.python, runtime / 'python', symlinks=True)
avr = runtime / 'avrdude-slic3r'
shutil.copyfile(args.programmer, avr)
avr.chmod(0o755)
(runtime / 'programmer.sha256').write_text(hashlib.sha256(avr.read_bytes()).hexdigest()+'\n',encoding='ascii')
launcher = bin_dir / 'vertex-viewer'
shutil.copyfile(here / 'vertex-viewer.sh', launcher)
launcher.chmod(0o755)
