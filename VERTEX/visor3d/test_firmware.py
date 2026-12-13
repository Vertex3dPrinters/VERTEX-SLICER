"""Offline release and USB tests. No printer commands are sent to a serial port."""
import json,unittest,queue,threading,os,hashlib
from unittest.mock import patch,Mock
from pathlib import Path
import firmware_update as fw
from server import Printer

def make_release(model='XL',ver='3.14.2-8240'):
    name='VERTEX_'+model+'_E3D_V6_'+ver+'_EN_ES.hex'
    tag='vtx'+ver
    return dict(tag_name=tag,draft=False,prerelease=False,body='Release notes',assets=[
        dict(name=name,digest='sha256:'+'1'*64,browser_download_url=fw.RELEASES+'/download/'+tag+'/'+name)])

def machine(model='XL',ver='3.14.1+8237'):
    return [f'FIRMWARE_NAME:Vertex-Firmware {ver}_a1234 based on Marlin MACHINE_TYPE:Vertex {model} EXTRUDER_COUNT:1','ok']

def image():
    def row(offset,k,data):
        r=bytes([len(data)])+offset.to_bytes(2,'big')+bytes([k])+data
        return ':'+(r+bytes([-sum(r)%256])).hex()+'\n'
    end=row(0,1,b'')
    part=''.join(row(i,0,b'\x00'*128) for i in range(0,65536,128))
    return (part+row(0,2,b'\x10\x00')+part+end+row(0,0,bytes.fromhex('a55ab44b'))+end).encode()

class Tests(unittest.TestCase):
    def setUp(self):
        self.p=p=Printer('COM4')
        p.state.update(connected=True,port='COM4',motion_hold=None)
        p.serial=Mock()
        p.serial.is_open=True
        p.serial.close.side_effect=lambda:setattr(p.serial,'is_open',False)
        self.temp='ok T:23.0 /0.0 B:22.3 /0.0 T0:23.0 /0.0'
        self.sd='Not SD printing'
        self.ident=fw.identify(machine())
        p.exchange=lambda cmd,*args:{'M115':machine(),'M105':[self.temp],'M27':[self.sd,'ok']}[cmd]
    def test_models(self):
        self.assertEqual(self.ident,dict(current='3.14.1-8237',model='XL',incompatible=False))
        self.assertEqual(fw.identify(machine('L','3.11.0-5814'))['model'],'L')
        with self.assertRaises(ValueError):fw.identify(machine('MK3'))
        self.assertTrue(fw.identify(machine()+[])['current'])
        self.assertTrue(fw.identify([machine()[0]+' HOTEND:REVO'])['incompatible'])
    def test_filter(self):
        valid=make_release()
        bad=make_release()
        bad['assets'][0]['browser_download_url']='https://example.org/a.hex'
        for r in [dict(valid,prerelease=True),dict(valid,draft=True),make_release('L'),bad,dict(valid,tag_name='vertex-slicer-2.9.9')]:
            self.assertIsNone(fw.latest([r],'XL'))
        self.assertEqual(fw.latest([make_release(ver='3.9.0-1111'),valid],'XL')['target'],'3.14.2-8240')
        valid['assets'][0]['digest']=None
        self.assertIsNone(fw.latest([valid],'XL'))
    def test_hex(self):
        data=image()
        fw.validate(data,dict(hash=hashlib.sha256(data).hexdigest()))
        with self.assertRaises(ValueError):fw.validate(data,dict(hash='0'*64))
        for bad in [data[:-13],data.replace(b':80',b':81',1),data+data]:
            with self.assertRaises(ValueError):fw.validate(bad,dict(hash=hashlib.sha256(bad).hexdigest()))
    def test_reject(self):
        for state in ['SD printing byte 1/100','SD print paused','Print saved','']:
            self.sd=state
            with self.assertRaises(ValueError):fw.preflight(self.p,self.ident)
        self.sd='Not SD printing'
        for val in ['ok T:99 /0 B:20 /0','ok T:20 /0 B:40 /0','ok T:29 /210 B:23 /0','ok T:0 /0 B:21 /0','ok T:23 /0 B:23 /60','ok']:
            self.temp=val
            with self.assertRaises(ValueError):fw.preflight(self.p,self.ident)
    def test_confirm_without_offer(self):
        with self.assertRaises(ValueError):self.p.updates.confirm(self.p,{})
        self.assertTrue(self.p.commands.empty())
    def test_integration(self):
        p=self.p
        u=p.updates
        data=image()
        rel=make_release()
        rel['assets'][0]['digest']='sha256:'+hashlib.sha256(data).hexdigest()
        with patch.object(fw,'AVR',Path(__file__)),patch.dict(os.environ,VERTEX_AVR_SHA256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()),patch.object(fw,'usb',return_value=('COM4','test')),patch.object(fw,'get',side_effect=[json.dumps([rel]),data]),patch.object(fw.subprocess,'run',return_value=Mock(returncode=0)) as avr:
            with patch.object(threading.Thread,'start'):
                u.connect(self.ident,'COM4')
            u.search(u.serial_session,self.ident)
            offer=u.snapshot()
            self.assertEqual(offer['phase'],'available')
            args=dict(nonce=offer['nonce'],hardware='EINSY_E3D_V6',model='XL',target=offer['target'],idle=True)
            for k,v in [('hardware','REVO'),('target','9.0.0'),('nonce',''),('model','L'),('idle',False)]:
                with self.assertRaises(ValueError):u.confirm(p,{**args,k:v})
            u.confirm(p,args)
            with self.assertRaises(ValueError):u.confirm(p,args)
            self.assertTrue(p.commands.get_nowait()['firmware'])
            u.install(p)
            self.assertFalse(p.serial.is_open)
            self.assertEqual(u.snapshot()['phase'],'reboot')
            self.assertEqual(avr.call_count,2)
            for num,call in enumerate(avr.call_args_list):
                self.assertEqual(call.args[0][-1],f'flash:w:{num}:firmware.hex:i')
                self.assertNotIn('-V',call.args[0])
            u.connect(fw.identify(machine(ver='3.14.2+8240')),'COM4')
            self.assertEqual(u.snapshot()['phase'],'done')
            u.set('reboot')
            u.connect(self.ident,'COM4')
            self.assertEqual(u.snapshot()['phase'],'error')
    def test_no_downgrade(self):
        with patch.object(fw,'get',return_value=json.dumps([make_release(ver='3.14.1-8236')])):
            self.p.updates.search(0,self.ident)
            self.assertEqual(self.p.updates.snapshot()['phase'],'current')

if __name__=='__main__':unittest.main()
