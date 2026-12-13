from comp298 import *
env()
# Force only the resource and link steps via the configured MSVC/Ninja rules.
for name in ['PrusaSlicer.rc','PrusaSlicer-gcodeviewer.rc']:
    rc=build/'src'/name
    import re
    data=re.sub(rb'VERTEX SLICER-2\.9\.8(?:\+UNKNOWN|\.\d+)', b'VERTEX SLICER-2.9.8.6', rc.read_bytes())
    data=re.sub(rb'2,9,8,\d+',b'2,9,8,6',data)
    rc.write_bytes(data)
exe=['src/prusa-slicer.exe','src/prusa-slicer-console.exe','src/prusa-gcodeviewer.exe']
for target in [f'src/CMakeFiles/PrusaSlicer_app_{t}.dir/PrusaSlicer{suffix}.rc.res' for t,suffix in [('gui',''),('console',''),('gcodeviewer','-gcodeviewer')]]+exe:
 cmdline=subprocess.check_output(['ninja','-t','commands','-s',target],cwd=build).decode('utf8').strip()
 assert len(cmdline.splitlines())==1 and ('cmcldeps' in cmdline or 'vs_link_exe' in cmdline or 'rc.exe' in cmdline)
 print('building',target,flush=True)
 subprocess.run(cmdline,cwd=build,check=True)
print('PASS')
