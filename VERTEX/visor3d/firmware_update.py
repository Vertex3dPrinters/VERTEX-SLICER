"""Stable VERTEX Einsy updates. The viewer's single serial owner performs all USB work."""
import hashlib, json, os, re, secrets, subprocess, tempfile, threading, time, urllib.request
from pathlib import Path
from serial.tools import list_ports

REPO = 'Vertex3dPrinters/VERTEX-XL-L-Firmware'
RELEASES = 'https://github.com/'+REPO+'/releases'
API = 'https://api.github.com/repos/'+REPO+'/releases?per_page=100'
AVR = Path(__file__).resolve().parent.parent/('avrdude-slic3r.exe' if os.name == 'nt' else 'avrdude-slic3r')
LEGACY = ('vtx3.11.0-release','firmware_VERTEX_L_3.11.0.hex')
PINS = {LEGACY:'ebb5622d150ea9cff16e59ad7b33c921103da12241639582dc46f11e476305c3',
    ('vtx3.14.1-8237','VERTEX_XL_E3D_V6_3.14.1-8237_EN_ES_CS_PL.hex'):
    '9ee0d0199556bd152ec58d71f4ae0d1208cd056a4cfefbc559bdf6d922f4c181'}
BUSY = {'pending','download','preflight','writing','languages','reboot'}
VERSION = r'(\d{1,3}\.\d{1,3}\.\d{1,3})(?:[-+](\d{1,7}))?'

def version(v):
    m=re.fullmatch(VERSION,v)
    if not m: raise ValueError('Versión de firmware desconocida.')
    return tuple(map(int,m[1].split('.')))+(int(m[2] or 0),)

def identify(lines):
    line=next((x for x in lines if 'FIRMWARE_NAME:' in x and 'MACHINE_TYPE:' in x),'')
    model=re.search(r'\bMACHINE_TYPE:VERTEX[ _-]+(XL|L)(?=\s+(?:EXTRUDER_COUNT|UUID):|\s*$)',line,re.I)
    if not model: raise ValueError('No se ha podido identificar una VERTEX L o XL.')
    ver=re.search(r'FIRMWARE_NAME:[^\s:]+(?:\s+|_)(?:v)?'+VERSION+r'(?=[_\s+]|$)',line,re.I)
    return dict(model=model[1].upper(),current=(ver[1]+('-'+ver[2] if ver[2] else '')) if ver else '',
        incompatible=bool(re.search(r'REVO|HOTEND:(?!E3D[_ -]?V6\b|V6\b)',line,re.I)))

def get(url,limit):
    req=urllib.request.Request(url,headers={'User-Agent':'VERTEX-SLICER','Accept':'application/vnd.github+json' if url==API else 'application/octet-stream'})
    with urllib.request.urlopen(req,timeout=18) as r:
        if not re.match(r'^https://(?:github\.com|api\.github\.com|(?:release-assets|objects)\.githubusercontent\.com)/',r.geturl()):
            raise ValueError('Origen de descarga incorrecto.')
        data=r.read(limit+1)
        if len(data)>limit: raise ValueError('Descarga demasiado grande.')
        return data

def latest(releases,model):
    choices=[]
    if not isinstance(releases,list): raise ValueError('Respuesta de GitHub incorrecta.')
    for r in releases:
        if r.get('draft') is not False or r.get('prerelease') is not False: continue
        tag=r['tag_name']
        for a in r.get('assets',[]):
            name=a['name']
            if (tag,name)==LEGACY and model=='L':
                target='3.11.0-5814'
            else:
                m=re.fullmatch(r'VERTEX_(XL|L)_E3D_V6_(\d+\.\d+\.\d+-\d+)(?:_[A-Z]{2})*\.hex',name)
                if not m or model!=m[1] or tag!='vtx'+m[2]: continue
                target=m[2]
            url=RELEASES+'/download/'+tag+'/'+name
            if a.get('browser_download_url')!=url: continue
            pin=PINS.get((tag,name))
            digest=a.get('digest') or ('sha256:'+pin if pin else '')
            if not re.fullmatch(r'sha256:[0-9a-f]{64}',digest) or (pin and digest!='sha256:'+pin): continue
            notes=re.sub('<[^>]+>',' ',r.get('body') or '').strip()
            choices.append(dict(target=target,name=name,url=url,hash=digest[7:],notes=notes[:5500],tag=tag))
    if not choices: return None
    best=max(choices,key=lambda a:version(a['target']))
    if sum(c['target']==best['target'] for c in choices)!=1: raise ValueError('Hay varias imágenes para la misma versión.')
    return best

def validate(data,asset):
    if hashlib.sha256(data).hexdigest()!=asset['hash']: raise ValueError('El SHA-256 del firmware no coincide.')
    # Two Intel HEX images. The 8 KiB boot section must never be written.
    ends=[0,0]
    part=base=0
    for line in data.splitlines():
        if not line: continue
        if part>=2 or not re.fullmatch(rb':[0-9a-fA-F]{10,520}',line): raise ValueError('Formato HEX inválido.')
        row=bytes.fromhex(line[1:].decode('ascii'))
        n,addr,k=row[0],int.from_bytes(row[1:3],'big'),row[3]
        if len(row)!=n+5 or sum(row)%256: raise ValueError('Registro HEX corrupto.')
        if k==1 and not addr and not n and ends[part]:
            part+=1
            base=0
        elif k in (2,4) and n==2 and addr==0:
            base=int.from_bytes(row[4:6],'big')<<(4 if k==2 else 16)
        elif k==0 and n and base+addr==ends[part]:
            if part==1 and not ends[1] and row[4:8]!=bytes.fromhex('a55ab44b'): raise ValueError('Catálogo de idiomas inválido.')
            ends[part]+=n
            if ends[part]>(253952,262144)[part]: raise ValueError('Imagen fuera del espacio permitido.')
        else: raise ValueError('Dirección HEX no admitida.')
    if part!=2 or ends[0]<100000: raise ValueError('Firmware o idiomas incompletos.')

def usb(port):
    devices=[p for p in list_ports.comports() if p.vid==0x2C99 or re.search(r'\b(?:VERTEX|PRUSA)\b',str(p.description),re.I)]
    port_pattern = r'COM[1-9]\d{0,3}' if os.name == 'nt' else r'/dev/(?:ttyACM\d+|ttyUSB\d+|cu\.[A-Za-z0-9._-]+)'
    if not re.fullmatch(port_pattern,port) or len(devices)!=1 or devices[0].device!=port:
        raise ValueError('Conecta una sola VERTEX por USB.')
    p=devices[0]
    if not (p.serial_number or p.location): raise ValueError('No se puede fijar la identidad USB.')
    return (p.device,p.vid,p.pid,p.serial_number,p.location)

def preflight(printer,identity):
    state=printer.snapshot()
    busy=state.get('busy') or {}
    if (not state['connected'] or state.get('error') or state.get('sensor_diagnostic') or state.get('motion_hold')
            or (busy and time.time()-busy.get('time',0)<10) or not printer.commands.empty()):
        raise ValueError('La impresora está ocupada o presenta un aviso.')
    if identify(printer.exchange('M115','FIRMWARE_NAME:',5))!=identity:
        raise ValueError('Ha cambiado la impresora. Vuelve a buscar.')
    for _ in range(2):
        lines=printer.exchange('M105','^ok T:',5)
        t=next((re.match(r'^ok T:([\d.]+)\s*/\s*([\d.]+).*?B:([\d.]+)\s*/\s*([\d.]+)',x) for x in lines if x.startswith('ok T:')),None)
        if not t or not all(5<=float(t[i])<40 and float(t[i+1])==0 for i in (1,3)):
            raise ValueError('Se requieren sensores válidos, cama y boquilla por debajo de 40 °C y calentadores apagados.')
        if 'Not SD printing' not in printer.exchange('M27',None,5):
            raise ValueError('Impresión activa, pausada o estado sin confirmar.')
        time.sleep(.25)

def flash(port,device,path,part):
    if usb(port)!=device: raise ValueError('Ha cambiado el dispositivo USB.')
    tool_hash=os.getenv('VERTEX_AVR_SHA256')
    if not tool_hash or hashlib.sha256(AVR.read_bytes()).hexdigest()!=tool_hash:
        raise ValueError('No se ha verificado el programador incluido. Reinstala VERTEX SLICER.')
    # Same patched programmer and two image indices as FirmwareDialog::prepare_mk3.
    args=[str(AVR),'-v','-p','atmega2560','-c',('wiring','arduino')[part],'-P',port,'-b','115200','-D']
    if part:args.append('-u')
    args+=['-U',f'flash:w:{part}:{path.name}:i']
    r=subprocess.run(args,cwd=path.parent,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                     creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=300)
    if r.returncode: raise RuntimeError('No se pudo verificar '+('el firmware' if not part else 'los idiomas')+'. Comprueba la impresora antes de reintentar.')

class Updates:
    def __init__(self):
        self.lock=threading.RLock()
        self.status={'phase':'offline'}
        self.identity=None
        self.serial_session=0
        self.expiry=self.next_check=0
        self.device=None

    def snapshot(self):
        with self.lock:
            if self.status['phase']=='reboot' and time.monotonic()>self.expiry:
                self.set('error',error='Sin confirmación del reinicio. Comprueba el USB, la pantalla y la versión.')
            return dict(self.status)

    def set(self,phase,**values):
        with self.lock:
            self.status.update(phase=phase,nonce='',error='')
            self.status.update(values)

    def occupied(self):
        return self.snapshot()['phase'] in BUSY

    def disconnect(self):
        with self.lock:
            self.serial_session+=1
            if self.status['phase']=='reboot':return
            self.identity=None
            if self.status['phase']!='error':
                self.status={'phase':'offline'}

    def connect(self,identity,port):
        with self.lock:
            self.serial_session+=1
            self.identity=identity
            self.port=port
            if self.status['phase']=='reboot':
                try:
                    exp=version(self.status['target'])
                    actual=version(identity['current'])
                    if (usb(port)!=self.device or identity['model']!=self.status['model'] or
                        actual!=exp or identity['incompatible']):raise ValueError()
                    self.set('done',current=identity['current'])
                except (ValueError,OSError):
                    self.set('error',error='El USB, modelo o versión tras el reinicio no coincide. Comprueba la impresora.')
                return
            if self.status['phase']=='error' and self.status.get('failed_flash'):
                self.status.update(identity,port=port)
                self.next_check=time.monotonic()+14400
                return
            self.status={**identity,'phase':'idle','port':port}
            self.next_check=0
            self.check()

    def check(self,manual=False):
        with self.lock:
            if not self.identity or self.occupied() or self.status['phase']=='checking':return
            if self.status['phase']=='available' and time.monotonic()>self.expiry:self.next_check=0
            now=time.monotonic()
            if now<self.next_check and not manual:return
            if manual and now<getattr(self,'retry',0):return
            self.retry=now+10
            self.next_check=now+14400
            self.status={**self.identity,'phase':'checking','port':self.port}
            if not self.identity['current'] or self.identity['incompatible']:
                self.set('unsupported')
                return
            threading.Thread(target=self.search,args=(self.serial_session,self.identity.copy()),daemon=True).start()

    def search(self,session,identity):
        try:
            asset=latest(json.loads(get(API,4000000)),identity['model'])
            with self.lock:
                if session!=self.serial_session:return
                if not asset:
                    self.set('unavailable')
                    return
                self.asset=asset
                new,current=version(asset['target']),version(identity['current'])
                if current>=new or (current[:3]==new[:3] and current[3]==0):
                    self.set('current' if current[3] or current[:3]>new[:3] else 'unknown_build')
                    return
                self.expiry=time.monotonic()+900
                self.status.update(asset,phase='available',nonce=secrets.token_urlsafe(24))
        except Exception:
            with self.lock:
                if session==self.serial_session:
                    self.next_check=time.monotonic()+900
                    self.set('error',error='No se pudo consultar GitHub. Comprueba la conexión y vuelve a buscar.')

    def confirm(self,printer,body):
        with self.lock:
            s=self.status
            if (s['phase']!='available' or time.monotonic()>self.expiry or not self.identity or
                body!={'nonce':s['nonce'],'hardware':'EINSY_E3D_V6','model':s['model'],'target':s['target'],'idle':True}):
                raise ValueError('Confirmación caducada o incorrecta. Vuelve a buscar.')
            if not os.getenv('VERTEX_AVR_SHA256') or not AVR.is_file(): raise ValueError('Actualiza desde el visor incluido en VERTEX SLICER.')
            state=printer.snapshot()
            if not state['connected'] or state['command'] or not printer.commands.empty(): raise ValueError('Impresora ocupada.')
            self.device=usb(self.port)
            self.set('pending')
            printer.commands.put(dict(command='Firmware',firmware=True,done=threading.Event()))

    def install(self,printer):
        # Runs in the serial worker; no concurrent commands or polling may own this port.
        try:
            if self.status['phase']!='pending': raise ValueError('Solicitud caducada.')
            self.set('download')
            asset=self.asset
            data=get(asset['url'],1500000)
            validate(data,asset)
            with tempfile.TemporaryDirectory(prefix='vertex-fw-') as td:
                path=Path(td)/'firmware.hex'
                path.write_bytes(data)
                self.set('preflight')
                preflight(printer,self.identity)
                if usb(self.port)!=self.device: raise ValueError('Dispositivo USB incorrecto.')
                with printer.write_lock:
                    with printer.lock:printer.state.update(connected=False,usb_connected=False,homed=False)
                    printer.serial.close()
                for part,label in enumerate(('writing','languages')):
                    self.set(label)
                    validate(path.read_bytes(),asset)
                    flash(self.port,self.device,path,part)
            self.expiry=time.monotonic()+90
            self.set('reboot')
        except Exception as exc:
            self.set('error',failed_flash=not printer.serial.is_open,error=str(exc) if isinstance(exc,(ValueError,RuntimeError)) else 'No se pudo completar la actualización. Comprueba la pantalla y el USB.')
            if not printer.serial.is_open:raise
