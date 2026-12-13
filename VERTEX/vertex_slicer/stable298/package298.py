"""Package VERTEX native stable for Windows x64, using the reviewed project resources."""
from comp298 import *
import zipfile,hashlib,json
vertex=here.parent
workspace=vertex.parent
i=workspace/'perfiles_prusaslicer/instalador'
version='2.9.8.6'
official=base/'PrusaSlicer-2.9.8.zip'
digest='225b91c988d06b0d6a41baf3bbe213dd6c0b6d4d3513f2f693d564207d080246'
commit='9d6d12461f0ac466fa3f923a266a6ba818ef464a'
dist=base/'dist' if public_checkout else vertex/'dist'
stage=dist/('VERTEX-SLICER-'+version)
runtime=stage/'PrusaSlicer'
payload=dist/f'distribution-{version}.zip'
setup=dist/f'VERTEX-SLICER-Setup-{version}.exe'
sources=dist/f'VERTEX-SLICER-Source-{version}.zip'
core=['PrusaSlicer.dll','prusa-slicer.exe','prusa-slicer-console.exe','prusa-gcodeviewer.exe']
csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
def sha(f):
    with open(f,'rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def compile_cs(target,resources,code):
    refs=['Windows.Forms','Drawing','Core','IO.Compression','IO.Compression.FileSystem','Web.Extensions']
    subprocess.run([csc,'/nologo','/target:winexe','/platform:x64','/optimize+','/codepage:65001',f'/out:{target}',f'/win32icon:{vertex}/reference/vertex-round.ico',
        *[f'/reference:System.{k}.dll' for k in refs],
        *[f'/resource:{f},{k}' for k,f in dict(resources,**{'vertex.ico':vertex/'reference/vertex-round.ico','vertex-logo.png':i/'vertex-logo.png'}).items()], *code],check=True)
    data=target.read_bytes()
    for f in resources.values():assert data.count(f.read_bytes())==1
    print(target,sha(target))
def bundle_viewer():
    # Keep the existing embeddable Python and 3D assets. Replace tracked runtime sources only.
    old=i/'dist/viewer.zip'
    viewer=base/'viewer.zip' if public_checkout else old
    avr=build/'bundled_deps/avrdude/avrdude-slic3r.exe'
    with zipfile.ZipFile(old) as z, zipfile.ZipFile(viewer.with_suffix('.tmp'),'w',compression=zipfile.ZIP_DEFLATED) as out:
        for entry in z.namelist():
            if entry in ('programmer.sha256','avrdude-slic3r.exe','visor3d/firmware_update.py','visor3d/firmware.js','visor3d/locale.js','visor3d/locale_strings.js'):continue
            if entry.startswith('visor3d/') and '/node_modules/' not in entry:
                out.write(workspace/entry,entry)
            else:out.writestr(entry,z.read(entry))
        for name in ('firmware_update.py','firmware.js','locale.js','locale_strings.js'):out.write(workspace/'visor3d'/name,'visor3d/'+name)
        out.write(avr,avr.name)
        out.writestr('programmer.sha256',sha(avr))
    with zipfile.ZipFile(viewer.with_suffix('.tmp')) as z:assert not z.testzip()
    viewer.with_suffix('.tmp').replace(viewer)
    return viewer
def public_profiles():
    import re
    target=base/('profiles-'+version+'.zip')
    with zipfile.ZipFile(i/'dist/profiles.zip') as source,zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED) as out:
        for entry in source.namelist():
            data=source.read(entry)
            if entry.endswith('.ini'):
                data=re.sub(rb'(?m)^(bed_custom_(?:model|texture) = )[A-Za-z]:[^\r\n]*[\\/](vertex_xl(?:_bed\.stl|\.svg))(\r?)$',rb'\1assets/\2\3',data)
                assert b'Users/' not in data and b'Users\\' not in data
            out.writestr(entry,data)
    return target
def launcher():
    viewer=bundle_viewer()
    stage.mkdir(exist_ok=True,parents=True)
    with zipfile.ZipFile(viewer) as z:
        assert not z.testzip()
        for name in z.namelist():
            if name.startswith('visor3d/') and '/node_modules/' not in name:
                assert z.read(name)==(workspace/name).read_bytes(),name
        assert z.read('viewer-service.py')==(i/'viewer-service.py').read_bytes()
    print('viewer',sha(viewer))
    compile_cs(stage/'VERTEX-SLICER.exe',{'profiles.zip':public_profiles(),'viewer.zip':viewer},[i/f'{c}.cs' for c in ('Installer','DesktopViewer','Launcher','VertexDistribution')]+[here/'WindowsTaskbar.cs'])
def resources():
    assert sha(official)==digest
    if public_checkout:
        assert json.loads((src/'VERTEX-BRANDING.json').read_text(encoding='utf-8'))['brand']=='VERTEX SLICER'
        assert '2.9.8' in (src/'version.inc').read_text(encoding='utf-8')
    else:
        assert subprocess.check_output(['git','-C',src,'rev-parse','HEAD'],text=True).strip()==commit
    runtime.mkdir(exist_ok=True,parents=True)
    with zipfile.ZipFile(official) as z:
        for info in z.infolist():
            if info.is_dir():continue
            assert info.filename.startswith('PrusaSlicer-2.9.8/')
            name=info.filename.split('/',1)[1]
            if name in core or (name.startswith('resources/') and (src/name).is_file()):continue
            target=runtime/name
            assert target.resolve().is_relative_to(runtime)
            target.parent.mkdir(exist_ok=True,parents=True)
            target.write_bytes(z.read(info))
    print('verified archive, native runtime and translations')
    shutil.copytree(src/'resources',runtime/'resources',dirs_exist_ok=True,copy_function=shutil.copyfile)
    print('branded resources copied')
    (stage/'distribution.json').write_text(json.dumps(dict(version=version,upstream='2.9.8',upstream_commit=commit,official_archive_sha256='sha256:'+digest,brand='VERTEX SLICER',update_channel='stable'),indent=2))
    shutil.copyfile(src/'LICENSE',stage/'AGPL-3.0.txt')
    for f in ('NOTICE.txt','README.md'):shutil.copyfile(vertex/f,stage/f)
    (stage/'samples').mkdir(exist_ok=True)
    shutil.copyfile(workspace/'visor3d/manual/prueba-laminador.stl',stage/'samples/prueba-laminador.stl')
def archive():
    if public_checkout:
        if sources.exists():
            raise FileExistsError(sources)
        dist.mkdir(parents=True,exist_ok=True)
        subprocess.run(['git','-C',src,'archive','--format=zip','--output='+str(sources),'HEAD'],check=True)
        return
    subprocess.run([sys.executable,vertex/'source_archive.py',src,vertex,sources],check=True)
    with zipfile.ZipFile(sources,'a',compression=zipfile.ZIP_DEFLATED) as z:
        for f in ('comp298.py','reuse298.py','package298.py','Setup298.cs','Uninstall298.cs','InstalledApp.cs','WindowsTaskbar.cs','validate298.py','README.md','badge.cjs','native_icons.py','materials.json','package_posix.py','vertex-viewer.sh','build_linux2986.sh','package_linux2986.sh','test_linux_gcode2986.sh','validate_linux2986.sh','test_ubuntu_clean2986.sh','package_macos.sh'):
            z.write(here/f,'VERTEX/vertex_slicer/stable298/'+f)
        for f in (here/'filaments').glob('*.ini'):
            z.write(f,'VERTEX/vertex_slicer/stable298/filaments/'+f.name)
        for f in ('viewer.zip','profiles.zip'):
            z.write(public_profiles() if f=='profiles.zip' else i/'dist'/f,'VERTEX/perfiles_prusaslicer/instalador/dist/'+f)
    with zipfile.ZipFile(sources) as z:
        assert not z.testzip()
        print('source',len(z.namelist()),sha(sources))
def pack():
    compile_cs(stage/'Uninstall-VERTEX-SLICER.exe',{},[here/'Uninstall298.cs',here/'InstalledApp.cs'])
    for name in core:shutil.copyfile(build/'src'/name,runtime/name)
    if (build/'src/OCCTWrapper.dll').exists():shutil.copyfile(build/'src/OCCTWrapper.dll',runtime/'OCCTWrapper.dll')
    assert (runtime/'resources/profiles/Vertex.ini').read_bytes()==(src/'resources/profiles/Vertex.ini').read_bytes()
    assert (stage/'VERTEX-SLICER.exe').is_file()
    assert not setup.exists()
    with zipfile.ZipFile(payload,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for f in sorted(stage.rglob('*')):
            if f.is_file():z.write(f,f.relative_to(stage).as_posix())
    with zipfile.ZipFile(payload) as z:
        assert not z.testzip()
        print('payload',len(z.namelist()),sha(payload))
    compile_cs(setup,{'distribution.zip':payload},[here/'Setup298.cs',here/'InstalledApp.cs',here/'WindowsTaskbar.cs'])
    print('engine',sha(runtime/core[0]))
def checksums():
    (dist/f'SHA256-{version}.txt').write_text(''.join(f'{sha(f)}  {f.name}\n' for f in (setup,sources)),encoding='ascii')
if __name__=='__main__':
    for action in sys.argv[1:]:
        print(time.ctime(),action)
        dict(launcher=launcher,resources=resources,archive=archive,pack=pack,checksums=checksums)[action]()
    print(time.ctime(),'PASS')