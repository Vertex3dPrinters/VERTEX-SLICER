"""Build the adapted sources in a short fresh directory, without modifying upstream."""
import os,subprocess,sys,shutil,time
from pathlib import Path
here=Path(__file__).resolve().parent
vs=Path('D:/Servidor/Tools/VS2022BuildTools')
project = here.parents[2]
public_checkout = (project / 'CMakeLists.txt').is_file()
default_base = project / 'build-windows' if public_checkout else Path('D:/Servidor/Temp/VERTEX/n298')
base = Path(os.environ.get('VERTEX_SLICER_BUILD_ROOT', default_base)).resolve()
src = Path(os.environ.get('VERTEX_SLICER_SOURCE', project if public_checkout else base / 's')).resolve()
deps = base / 'd'
build = base / 'b'
prefix = Path(os.environ.get('VERTEX_SLICER_DEPS_PREFIX', deps / 'destdir/usr/local')).resolve()
logs = Path(os.environ.get('VERTEX_SLICER_LOG_DIR', base / 'logs' if public_checkout else 'D:/Servidor/Logs/VERTEX'))
cm=vs/'Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe'
ninja=cm.parents[2]/'Ninja'
def env():
    var=subprocess.check_output([os.environ['COMSPEC'],'/d','/c',f'call {vs}/Common7/Tools/VsDevCmd.bat -no_logo -arch=x64 -host_arch=x64 && set'],encoding='mbcs',errors='replace')
    for line in var.splitlines():
        if '=' in line and not line.startswith('='):
            k,v=line.split('=',1)
            os.environ[k]=v
    os.environ['PATH']=str(ninja)+';'+str(cm.parent)+';'+os.environ['PATH']
    os.environ['CMAKE_POLICY_VERSION_MINIMUM']='3.5'
    os.environ['VSLANG']='1033'
    for tool in ('cl','rc','link','cmake','ninja','git','nmake'):
        print(tool,shutil.which(tool),flush=True)
        assert shutil.which(tool)
def run(name,*cmd):
    print(time.ctime(),name, *cmd,flush=True)
    with (logs/('n298-'+name+'.txt')).open('wb') as out:
        subprocess.run(cmd,stdout=out,stderr=subprocess.STDOUT,check=True)
def main():
    logs.mkdir(parents=True, exist_ok=True)
    env()
    if 'deps' in sys.argv:
        old=base.parent/'n15/d/downloads'
        for f in old.glob('*/*'):
            dst=deps/'downloads'/f.parent.name/f.name
            if (src/'deps'/('+'+f.parent.name)).exists() and f.is_file() and not dst.exists() and f.parent.name not in ['OCCT','z3','Boost','wxWidgets','OpenVDB']:
                dst.parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(f,dst)
        legacy_excludes = [] if public_checkout else ['-DPrusaSlicer_deps_PACKAGE_EXCLUDES=OCCT|z3']
        run('deps-config',cm,'-S',src/'deps','-B',deps,'-G','Ninja','-DCMAKE_BUILD_TYPE=Release','-DDEP_DEBUG=OFF','-DDEP_MAX_THREADS=4',*legacy_excludes,'-DDEP_wxWidgets_MAX_THREADS=7','-DPrusaSlicer_deps_DEP_INSTALL_PREFIX='+prefix.as_posix())
        run('deps',cm,'--build',deps,'--parallel','3','--','-k','6')
    if 'core' in sys.argv:
        sdk=Path(os.environ['WindowsSdkDir'])
        sdkver=os.environ['WindowsSDKVersion'].strip('/\\')
        psapi=sdk/'Lib'/sdkver/'um/x64/Psapi.Lib'
        assert (sdk/'Include'/sdkver/'winrt/windows.graphics.printing3d.h').is_file() and psapi.exists()
        run('config',cm,'-S',src,'-B',build,'-G','Ninja','-DCMAKE_BUILD_TYPE=Release','-DCMAKE_PREFIX_PATH='+prefix.as_posix(),'-DSLIC3R_STATIC=ON','-DPSAPI_LIB='+psapi.as_posix(),'-DSLIC3R_PCH=ON','-DSLIC3R_ENC_CHECK=OFF','-DSLIC3R_BUILD_TESTS=OFF','-DSLIC3R_RELEASE_DEBUG_SYMBOLS=OFF')
        # On Spanish MSVC with UTF-8 output, CMake decodes the localized
        # /showIncludes prefix as OEM. Repair only that exact byte sequence.
        rules=build/'CMakeFiles/rules.ninja'
        prefix_line='msvc_deps_prefix = Nota: inclusión del archivo: '.encode('utf8')
        incorrect=prefix_line.decode('cp850').encode('utf8')
        data=rules.read_bytes()
        if incorrect in data:
            rules.write_bytes(data.replace(incorrect,prefix_line))
        # Run the UTF-8 / no-BOM check with the existing Python interpreter.
        checked=0
        for folder in ('src/libslic3r','src/slic3r','bundled_deps/semver','bundled_deps/qoi','bundled_deps/avrdude'):
            for f in (src/folder).rglob('*'):
                if f.suffix.lower() not in ('.h','.hpp','.c','.cpp','.ipp','.inl','.cc') or not f.is_file():continue
                try:
                    data=f.read_bytes().decode('utf-8')
                    assert not data.startswith('\ufeff') and not any(x in data for x in ('\ufffe','\uffff'))
                except Exception:
                    print('encoding:',f)
                    raise
                checked+=1
        print('UTF8',checked,'PASS',flush=True)
        run('core',cm,'--build',build,'--target','PrusaSlicer_app_gui','PrusaSlicer_app_console','PrusaSlicer_app_gcodeviewer','OCCTWrapper','--parallel','4','--','-k','8')
    print(time.ctime(),'PASS')
if __name__=='__main__':main()