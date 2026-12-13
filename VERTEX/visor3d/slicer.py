"""Local PrusaSlicer jobs using the validated XL presets; no printer commands."""
import ctypes,json,math,os,re,secrets,shutil,struct,subprocess,tempfile,threading,time
from pathlib import Path

ROOT=Path(__file__).resolve().parent
PROFILES=ROOT.parent/'perfiles_prusaslicer/nuevos_rapidos'
MAX_UPLOAD=80*1024*1024

def slicer_executable():
    candidates=[Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Prusa3D/PrusaSlicer/prusa-slicer-console.exe']
    found=shutil.which('prusa-slicer-console') or shutil.which('prusa-slicer')
    if found:candidates.append(Path(found))
    return next((p for p in candidates if p.is_file()),None)

def removable_drives():
    if os.name!='nt':return []
    api=ctypes.windll.kernel32;result=[]
    for letter in 'DEFGHIJKLMNOPQRSTUVWXYZ':
        root=letter+':\\'
        if api.GetDriveTypeW(ctypes.c_wchar_p(root))!=2:continue
        label=ctypes.create_unicode_buffer(261);serial=ctypes.c_ulong()
        if not api.GetVolumeInformationW(ctypes.c_wchar_p(root),label,261,ctypes.byref(serial),None,None,None,0):continue
        try:free=shutil.disk_usage(root).free
        except OSError:continue
        result.append(dict(id=f'{letter}-{serial.value:08x}',root=root,label=label.value or 'Tarjeta SD / USB',free=free))
    return result

def model_size(data,suffix,placed=False):
    low=[math.inf]*3;high=[-math.inf]*3;count=0
    def vertex(values):
        nonlocal count
        point=tuple(map(float,values))
        if len(point)!=3 or not all(math.isfinite(v) for v in point):raise ValueError('El modelo contiene coordenadas inválidas.')
        for k,v in enumerate(point):low[k]=min(low[k],v);high[k]=max(high[k],v)
        count+=1
    if suffix=='.stl' and len(data)>=84 and 84+50*struct.unpack_from('<I',data,80)[0]==len(data):
        for offset in range(84,len(data),50):
            for i in range(3):vertex(struct.unpack_from('<fff',data,offset+12+i*12))
    else:
        try:text=data.decode('utf-8-sig')
        except UnicodeDecodeError:raise ValueError('El archivo no es un STL u OBJ válido.')
        for line in text.splitlines():
            fields=line.split()
            if fields and fields[0]==('vertex' if suffix=='.stl' else 'v'):vertex(fields[1:4])
    if count<3:raise ValueError('No se ha encontrado una superficie en el modelo.')
    size=[high[i]-low[i] for i in range(3)]
    if any(v<=0 for v in size):raise ValueError('El modelo no tiene volumen tridimensional.')
    if any(v>limit+.001 for v,limit in zip(size,[300,300,430])):raise ValueError('La pieza supera el volumen de la XL: 300 × 300 × 430 mm. Reduce su tamaño en PrusaSlicer.')
    if placed and any(low[i]<-.001 or high[i]>limit+.001 for i,limit in enumerate([300,300,430])):raise ValueError('Hay piezas fuera de la plataforma. Colócalas dentro antes de laminar.')
    return size

class Slicer:
    def __init__(self):
        self.lock=threading.Lock();self.jobs={};self.temporary=tempfile.TemporaryDirectory(prefix='vertex-slicer-')
    def catalog(self):
        profiles=json.loads((PROFILES/'perfiles_rapidos.json').read_text(encoding='utf-8'))['profiles']
        return dict(available=slicer_executable() is not None,nozzles=['0.25','0.4','0.6','0.8'],materials=['PLA','PETG'],profiles=[dict(id=str(i),nozzle=p['nozzle'],name=p['name'],height=p['layer_height']) for i,p in enumerate(profiles)])
    def start(self,options,data):
        catalog=self.catalog();exe=slicer_executable()
        if not exe:raise ValueError('Instala PrusaSlicer para poder laminar.')
        nozzle=options.get('nozzle');material=options.get('material');profile=next((p for p in catalog['profiles'] if p['id']==options.get('profile') and p['nozzle']==nozzle),None)
        if nozzle not in catalog['nozzles'] or material not in catalog['materials'] or not profile:raise ValueError('Selecciona una boquilla, material y calidad válidos.')
        name=Path(options.get('filename','')).name;suffix=Path(name).suffix.lower()
        if suffix not in ('.stl','.obj') or not 0<len(data)<=MAX_UPLOAD:raise ValueError('Usa un archivo STL u OBJ de hasta 80 MB.')
        placed=options.get('placed')=='1'
        size=model_size(data,suffix,placed)
        with self.lock:
            if any(j['status']=='slicing' for j in self.jobs.values()):raise ValueError('Ya hay una pieza laminándose. Espera a que termine.')
            for key,job in list(self.jobs.items()):
                if len(self.jobs)<4:break
                shutil.rmtree(Path(self.temporary.name)/key);del self.jobs[key]
            identity=secrets.token_hex(8);folder=Path(self.temporary.name)/identity;folder.mkdir()
            (folder/('model'+suffix)).write_bytes(data)
            self.jobs[identity]=dict(id=identity,status='slicing',name=name,size=size,nozzle=nozzle,material=material,quality=profile['name'],filename='VX'+identity[:6].upper()+'.gco')
        thread=threading.Thread(target=self.run,args=(identity,exe,folder,suffix,profile,material,nozzle,options.get('supports')=='1',placed),daemon=True);thread.start()
        return self.snapshot(identity)
    def snapshot(self,identity):
        with self.lock:
            if identity not in self.jobs:raise ValueError('Este laminado ya no está disponible. Vuelve a laminar la pieza.')
            return dict(self.jobs[identity])
    def run(self,identity,exe,folder,suffix,profile,material,nozzle,supports,placed=False):
        try:
            command=[str(exe),'--load',str(PROFILES/'printer'/f'VERTEX XL {nozzle} mm.ini'),'--load',str(PROFILES/'print'/(profile['name']+'.ini')),'--load',str(PROFILES/'filament'/f'Prusament {material} - VERTEX XL {nozzle} mm.ini'),
                *(['--dont-arrange'] if placed else ['--center','150,150']),'--ensure-on-bed','--no-binary-gcode','--post-process','','--support-material' if supports else '--no-support-material','--export-gcode','--output',str(folder/'print.gcode'),str(folder/('model'+suffix))]
            with (folder/'slicer.log').open('w',encoding='utf-8') as log:
                result=subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,timeout=1800,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            if result.returncode or not (folder/'print.gcode').is_file():
                message=(folder/'slicer.log').read_text(encoding='utf-8',errors='replace')[-2000:]
                raise ValueError('PrusaSlicer no pudo laminar la pieza. '+message)
            info={}
            with (folder/'print.gcode').open(encoding='utf-8',errors='replace') as stream:
                for line in stream:
                    for key,pattern in [('duration',r'; estimated printing time \(normal mode\) = (.+)'),('filament',r'; filament used \[g\] = (.+)')]:
                        match=re.match(pattern,line)
                        if match:info[key]=match[1].strip()
            with self.lock:self.jobs[identity].update(status='ready',bytes=(folder/'print.gcode').stat().st_size,**info)
        except Exception as error:
            with self.lock:self.jobs[identity].update(status='error',error=str(error))
    def output(self,identity):
        job=self.snapshot(identity)
        if job['status']!='ready':raise ValueError('Primero termina de laminar la pieza.')
        return Path(self.temporary.name)/identity/'print.gcode',job['filename']
    def export(self,identity,drive_id):
        source,name=self.output(identity)
        with self.lock:return export_file(source,name,drive_id)

EXPORT_LOCK=threading.Lock()
def export_file(source,name,drive_id):
    if Path(name).name!=name or name in ('','.','..'):raise ValueError('Nombre de archivo inválido.')
    with EXPORT_LOCK:
        drive=next((d for d in removable_drives() if d['id']==drive_id),None)
        if not drive:raise ValueError('La tarjeta se ha desconectado. Conéctala y vuelve a exportar.')
        if drive['free']<source.stat().st_size+1024*1024:raise ValueError('La tarjeta no tiene espacio suficiente.')
        destination=Path(drive['root'])/name
        if destination.exists():raise ValueError('Este archivo ya está en la tarjeta. No se ha sobrescrito.')
        temporary=None
        try:
            with tempfile.NamedTemporaryFile(dir=drive['root'],prefix='.vertex-',suffix='.tmp',delete=False) as output:
                temporary=Path(output.name)
                with source.open('rb') as stream:shutil.copyfileobj(stream,output,1024*1024)
                output.flush();os.fsync(output.fileno())
            if not any(d['id']==drive_id for d in removable_drives()):raise ValueError('La tarjeta cambió durante la copia. Vuelve a exportar.')
            os.rename(temporary,destination)
        finally:
            if temporary and temporary.exists():temporary.unlink()
    return dict(filename=name,drive=drive['root'],bytes=source.stat().st_size)
