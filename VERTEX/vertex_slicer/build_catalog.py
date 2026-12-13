"""Build the native, read-only VERTEX system catalog from the validated XL presets."""
import json
from catalog_materials import material_catalog
import configparser
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parent
GREEN = '#70BF37'


def flat(path):
    config = configparser.ConfigParser(interpolation=None, strict=True)
    config.optionxform = str
    config.read_string('[preset]\n' + path.read_text(encoding='utf-8-sig'))
    return dict(config['preset'])


def catalog(source):
    profiles = Path(source) / 'resources/profiles'
    assets = profiles / 'Vertex'
    assets.mkdir(parents=True, exist_ok=True)
    reference = HERE / 'reference/Vertex'
    for name in ('VERTEX_L_thumbnail.png', 'VERTEX_XL_thumbnail.png', 'vertex_l.svg', 'vertex_l_bed.stl'):
        shutil.copy2(reference / name, assets / name)
    validated = WORKSPACE / 'perfiles_prusaslicer/nuevos_rapidos'
    for name in ('vertex_xl.svg', 'vertex_xl_bed.stl'):
        shutil.copy2(validated / 'assets' / name, assets / name)
    sections = [('vendor', dict(name='VERTEX 3D', repo_id='vertex', config_version='1.1.1'))]
    for model, height in (('XL', 430), ('L', 230)):
        sections.append(('printer_model:VERTEX_' + model, dict(name='VERTEX ' + model,
            variants='0.4; 0.25; 0.6; 0.8', technology='FFF', family='VERTEX',
            bed_model=f'vertex_{model.lower()}_bed.stl', bed_texture=f'vertex_{model.lower()}.svg',
            thumbnail=f'VERTEX_{model}_thumbnail.png',
            default_materials=f'PLA - VERTEX {model} 0.4 mm; PETG - VERTEX {model} 0.4 mm')))
        for kind in ('printer', 'print', 'filament'):
            for path in sorted((validated / kind).glob('*.ini')):
                name = path.stem.removeprefix('Prusament ').replace('VERTEX XL', 'VERTEX ' + model)
                data = {key: value.replace('Prusament ', '').replace('VERTEX XL', 'VERTEX ' + model).replace('VERTEX_XL', 'VERTEX_' + model)
                        for key, value in flat(path).items()}
                if kind == 'printer':
                    data['max_print_height'] = str(height)
                    data['bed_custom_model'] = data['bed_custom_texture'] = ''
                    data['extruder_colour'] = GREEN
                    if model == 'L':
                        data['start_gcode'] = data['start_gcode'].replace(r'P \"XL\"', r'P \"L\"').replace('M115 U3.14.1 ', 'M115 U3.11.0 ')
                if kind == 'filament':
                    data['filament_colour'] = GREEN
                sections.append((kind + ':' + name, data))
    report=material_catalog(sections)
    text = '# VERTEX SLICER system presets\n\n' + '\n'.join(
        '[' + name + ']\n' + '\n'.join(key + ' = ' + value for key, value in data.items()) + '\n'
        for name, data in sections)
    assert 'prusament' not in text.lower() and 'prusa polymers' not in text.lower()
    (profiles / 'Vertex.ini').write_text(text, encoding='utf-8')
    (profiles / 'Vertex.idx').write_text('min_slic3r_version = 2.9.6\n1.1.1 VERTEX XL and L system presets\n', encoding='utf-8')
    assert sum(name.startswith('printer:') for name, _ in sections) == 8
    assert sum(name.startswith('print:') for name, _ in sections) == 2*len(list((validated/'print').glob('*.ini')))
    assert sum(name.startswith('filament:') for name, _ in sections)  > 950
    assert dict(sections)['printer:VERTEX L 0.4 mm']['max_print_height'] == '230'
    assert r'P \"L\"' in dict(sections)['printer:VERTEX L 0.4 mm']['start_gcode']
    return report

def cli():
    result=catalog(sys.argv[1])
    if len(sys.argv)>2:
        Path(sys.argv[2]).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print('PASS: native VERTEX catalog, XL 430 / L 230, eight printers;', len(result), 'materials reviewed')


if __name__ == '__main__':
    cli()