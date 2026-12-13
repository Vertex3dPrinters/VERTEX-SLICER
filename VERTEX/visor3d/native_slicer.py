"""Run the original PrusaSlicer GUI in an isolated local browser session."""
import hashlib,json,os,re,secrets,subprocess,threading,time,urllib.request
from urllib.parse import urlencode
from pathlib import Path
from slicer import MAX_UPLOAD,export_file
ROOT=Path(__file__).resolve().parent/'native_prusa'
NAME='vertex-xl-prusaslicer'
IMAGE='vertex-prusaslicer-web:2.9.6'
NO_WINDOW=getattr(subprocess,'CREATE_NO_WINDOW',0)
LOCK=threading.Lock()

def docker(*args,timeout=30):
    result=subprocess.run(['docker',*args],capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout,creationflags=NO_WINDOW)
    if result.returncode:raise RuntimeError(result.stderr.strip()[-600:] or 'Docker no está disponible.')
    return result.stdout.strip()

def status():
    try:
        with urllib.request.urlopen('http://127.0.0.1:8766/vnc.html',timeout=1) as response:ready=response.status==200
    except OSError:ready=False
    token=(ROOT/'configs/native-token.conf').read_text(encoding='utf-8').split(':',1)[0]
    if not re.fullmatch(r'[A-Za-z0-9_-]{40,80}',token):raise ValueError('Token de sesión nativa inválido.')
    query=urlencode(dict(autoconnect=1,resize='scale',show_dot=0,path='websockify?token='+token))
    return dict(ready=ready,url='http://127.0.0.1:8766/vnc.html?'+query,version='2.9.6',files=files())

def start():
    with LOCK:
        try:
            existing=json.loads(docker('inspect',NAME,'--format','{{json .Config.Labels}}')) or {}
            if existing.get('com.vertex.app')!='native-prusaslicer-2.9.6':raise ValueError('Existe una sesión anterior con ese nombre; no se ha modificado.')
            docker('start',NAME)
        except RuntimeError:
            docker('image','inspect',IMAGE,'--format','{{.Id}}')
            mounts=[]
            for folder in ['configs','prints','models']:
                path=(ROOT/folder).resolve();path.mkdir(exist_ok=True,parents=True)
                mounts+=['--mount',f'type=bind,source={path},target=/{folder}']
            docker('run','-d','--name',NAME,'--init','--user','slic3r','--security-opt','no-new-privileges','--cap-drop','ALL','--memory','3g','--cpus','4','--shm-size','512m',
                '--label','com.vertex.app=native-prusaslicer-2.9.6','-p','127.0.0.1:8766:8080',*mounts,'--mount','type=volume,source=vertex-xl-prusa-wine,target=/home/slic3r/.wine','--entrypoint','/bin/bash',IMAGE,'/configs/native-start.sh',timeout=60)
    return status()

def files():
    result=[]
    for p in (ROOT/'prints').glob('*'):
        if not p.is_file() or p.is_symlink() or p.suffix.lower() not in ('.gcode','.gco'):continue
        info=p.stat()
        if info.st_size<100 or time.time()-info.st_mtime<1:continue
        with p.open('rb') as stream:
            stream.seek(max(0,info.st_size-4096));tail=stream.read()
        if b'prusaslicer_config = end' not in tail:continue
        identity=hashlib.sha256((p.name+':'+str(info.st_size)+':'+str(info.st_mtime_ns)).encode()).hexdigest()[:24]
        result.append(dict(id=identity,name=p.name,bytes=info.st_size,modified=info.st_mtime))
    return sorted(result,key=lambda f:f['modified'],reverse=True)

def output(identity):
    item=next((item for item in files() if item['id']==identity),None)
    if not item:raise ValueError('El G-code no está terminado o ha cambiado. Vuelve a seleccionarlo.')
    return ROOT/'prints'/item['name'],item['name']

def export(identity,drive):
    path,name=output(identity)
    return export_file(path,name,drive)

def upload(filename,data):
    name=Path(filename).name
    if Path(name).suffix.lower() not in ('.stl','.obj','.3mf','.amf','.step','.stp') or not 0<len(data)<=MAX_UPLOAD:raise ValueError('Usa STL, OBJ, 3MF, AMF o STEP de hasta 80 MB.')
    if not status()['ready']:raise ValueError('Espera a que PrusaSlicer termine de arrancar.')
    safe=re.sub(r'[^a-zA-Z0-9_.-]+','_',Path(name).stem)[:70]+'_'+secrets.token_hex(3)+Path(name).suffix.lower()
    target=ROOT/'models'/safe;target.write_bytes(data)
    try:
        docker('exec','-d','-e','DISPLAY=:0','-e','WINEPREFIX=/home/slic3r/.wine','-e','WINEDEBUG=-all','-e','WINEDLLOVERRIDES=mscoree,mshtml=;msvcp140,vcruntime140,vcruntime140_1=n,b',NAME,'/usr/lib/wine/wine64','/opt/prusa-2.9.6/PrusaSlicer-2.9.6/prusa-slicer.exe','--datadir','Z:/configs/windows/PrusaSlicer','--single-instance','Z:/models/'+safe)
    except Exception:
        target.unlink();raise
    return dict(loaded=True,name=name)
