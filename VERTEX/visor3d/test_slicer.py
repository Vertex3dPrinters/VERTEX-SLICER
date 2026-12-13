import json,struct,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from slicer import Slicer,PROFILES,model_size

FIXTURE=Path(__file__).parent/'manual/prueba-laminador.stl'
class SlicerTests(unittest.TestCase):
 def test_profiles_all_nozzles_are_ready(self):
  service=Slicer();self.addCleanup(service.temporary.cleanup);catalog=service.catalog()
  for n in catalog['nozzles']:
   self.assertTrue((PROFILES/'printer'/f'VERTEX XL {n} mm.ini').is_file())
   for material in catalog['materials']:self.assertTrue((PROFILES/'filament'/f'Prusament {material} - VERTEX XL {n} mm.ini').is_file())
   for p in [p for p in catalog['profiles'] if p['nozzle']==n]:self.assertTrue((PROFILES/'print'/(p['name']+'.ini')).is_file())
 def test_geometry_limits_and_formats(self):
  self.assertEqual(model_size(FIXTURE.read_bytes(),'.stl'),[20,20,5])
  self.assertEqual(model_size(b'v 0 0 0\nv 12 13 14\nv 2 3 4','.obj'),[12,13,14])
  for data in (b'v 0 0 0\nv 301 20 1\nv 2 3 4',b'v nan 0 0\nv 1 2 3',b'junk'):
   with self.assertRaises(ValueError):model_size(data,'.obj')
  with self.assertRaisesRegex(ValueError,'fuera'):model_size(b'v -1 0 0\nv 2 3 4\nv 1 1 1','.obj',placed=True)
 def test_real_slicing_preserves_editor_placement(self):
  data=bytearray(FIXTURE.read_bytes())
  for offset in range(84,len(data),50):
   for i in range(3):
    x,y,z=struct.unpack_from('<fff',data,offset+12+i*12);struct.pack_into('<fff',data,offset+12+i*12,x+40,y+60,z)
  service=Slicer();self.addCleanup(service.temporary.cleanup);profile=next(p for p in service.catalog()['profiles'] if p['nozzle']=='0.4' and float(p['height'])==.2)
  job=service.start(dict(nozzle='0.4',material='PLA',profile=profile['id'],filename='placed.stl',placed='1'),data);deadline=time.time()+90
  while job['status']=='slicing' and time.time()<deadline:time.sleep(.1);job=service.snapshot(job['id'])
  self.assertEqual(job['status'],'ready',job);output,_=service.output(job['id']);gcode=output.read_text()
  self.assertIn('G1 X40.',gcode);self.assertIn('Y60.',gcode);self.assertNotIn('G1 X159.',gcode,'Placed models must not be recentered by the CLI')
 def test_export_no_overwrite_disconnect_and_space(self):
  service=Slicer();self.addCleanup(service.temporary.cleanup)
  folder=Path(service.temporary.name)/'test';folder.mkdir();source=folder/'print.gcode';source.write_bytes(b'G90\nM104 S0\n')
  service.jobs['test']=dict(id='test',status='ready',filename='VXTEST01.gco')
  with tempfile.TemporaryDirectory() as directory:
   drive=dict(id='card-serial',root=directory,label='TEST',free=10**9)
   with patch('slicer.removable_drives',return_value=[drive]):
    result=service.export('test',drive['id']);self.assertEqual(result['bytes'],source.stat().st_size)
    self.assertEqual((Path(directory)/result['filename']).read_bytes(),source.read_bytes())
    with self.assertRaisesRegex(ValueError,'sobrescrito'):service.export('test',drive['id'])
   self.assertEqual(list(Path(directory).glob('*.tmp')),[])
   with patch('slicer.removable_drives',return_value=[]):
    with self.assertRaisesRegex(ValueError,'desconectado'):service.export('test',drive['id'])
   with patch('slicer.removable_drives',return_value=[{**drive,'free':0}]):
    with self.assertRaisesRegex(ValueError,'espacio'):service.export('test',drive['id'])
   (Path(directory)/result['filename']).unlink()
   with patch('slicer.removable_drives',side_effect=[[drive],[]]):
    with self.assertRaisesRegex(ValueError,'cambió'):service.export('test',drive['id'])
   self.assertEqual(list(Path(directory).iterdir()),[],'Removal during copying leaves no partial output')
 def test_real_slicing_all_nozzles_and_petg(self):
  service=Slicer();self.addCleanup(service.temporary.cleanup);catalog=service.catalog()
  for nozzle,material in [('0.25','PLA'),('0.4','PLA'),('0.6','PLA'),('0.8','PLA'),('0.4','PETG')]:
   profile=next(p for p in catalog['profiles'] if p['nozzle']==nozzle and float(p['height'])>=.15)
   job=service.start(dict(nozzle=nozzle,material=material,profile=profile['id'],filename='test.stl'),FIXTURE.read_bytes());deadline=time.time()+90
   while job['status']=='slicing' and time.time()<deadline:time.sleep(.1);job=service.snapshot(job['id'])
   self.assertEqual(job['status'],'ready',job)
   output,_=service.output(job['id']);gcode=output.read_text()
   self.assertIn('M220 S100',gcode);self.assertIn('M104 S150',gcode);self.assertIn('G80 N7 C3 L0 R0 F0 B0',gcode)
   self.assertIn(f'; nozzle_diameter = {nozzle}',gcode);self.assertTrue(job['duration']);self.assertGreater(job['bytes'],1000)
   self.assertNotIn('; binary_gcode = 1',gcode)
if __name__=='__main__':unittest.main()
