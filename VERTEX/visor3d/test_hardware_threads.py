import ast,json,math,unittest
from pathlib import Path
from hardware_threads import thread_mesh,PITCH
class ThreadTests(unittest.TestCase):
 def test_countersunk_shaft_stops_below_the_socket_recess(self):
  tree=ast.parse((Path(__file__).parent/'prepare_hardware.py').read_text(encoding='utf-8-sig'))
  functions=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='geometry_for']
  scope=dict(shape_for=lambda *args:None,tessellate=lambda shape:([],[]),thread_mesh=thread_mesh)
  exec(compile(ast.Module(body=functions,type_ignores=[]),'geometry_for','exec'),scope)
  for d,length in [(3,10),(4,16)]:
   p,idx=scope['geometry_for']('countersunk_screw',d,length)
   self.assertAlmostEqual(min(p[2::3]),-length)
   self.assertAlmostEqual(max(p[2::3]),-d*.55)
   self.assertTrue(all(0<=i<len(p)//3 for i in idx))
 def test_all_hammer_nuts_lock_across_the_profile_slot(self):
  root=Path(__file__).parent;world=[]
  scope=dict(math=math,append_geometry=lambda p,*args:world.extend(p))
  tree=ast.parse((root/'prepare_hardware.py').read_text(encoding='utf-8-sig'))
  functions=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('dot','cross','normal','mount')]
  exec(compile(ast.Module(body=functions,type_ignores=[]),'mount','exec'),scope)
  nuts=[n for n in json.loads((root/'manual/hardware-placement.json').read_text())['items'] if n['kind']=='tnut']
  self.assertEqual(len(nuts),57)
  for nut in nuts:
   with self.subTest(head=nut['head']):
    slot=nut['slot_axis'];self.assertAlmostEqual(scope['dot'](slot,nut['out']),0,places=5)
    world.clear();scope['mount'](([-5.25,0,0,5.25,0,0],[]),nut)
    long_axis=[world[k+3]-world[k] for k in range(3)]
    self.assertAlmostEqual(scope['dot'](long_axis,slot),0,places=5)
    self.assertAlmostEqual(math.sqrt(scope['dot'](long_axis,long_axis)),10.5)
  vertical=[n for n in nuts if -250<n['head'][2]<200 and abs(n['out'][2])<.1]
  self.assertTrue(vertical);self.assertTrue(all(n['slot_axis']==[0,0,1] for n in vertical))
  front_back=[n for n in nuts if abs(n['head'][0])<150 and n['head'][2]<-310]
  self.assertTrue(front_back);self.assertTrue(all(n['slot_axis']==[1,0,0] for n in front_back))
 def test_metric_threads_have_helical_relief_and_open_internal_bores(self):
  for d in [2,3,4,5,12]:
   for internal in [False,True]:
    length=4*PITCH[d];p,indices=thread_mesh(d,length,internal)
    self.assertTrue(all(math.isfinite(x) for x in p));self.assertTrue(all(0<=i<len(p)//3 for i in indices))
    self.assertAlmostEqual(min(p[2::3]),0 if internal else -length);self.assertAlmostEqual(max(p[2::3]),length if internal else 0)
    row=8*33;radius=[math.hypot(p[k],p[k+1]) for k in range(row*3,(row+33)*3,3)]
    self.assertGreater(max(radius)-min(radius),.3*PITCH[d])
    # One pitch produces the same profile and a quarter-turn changes it.
    for j in range(33):
     a=(8*33+j)*3;b=(16*33+j)*3
     self.assertAlmostEqual(math.hypot(p[a],p[a+1]),math.hypot(p[b],p[b+1]),places=6)
    if internal:self.assertGreater(min(math.hypot(p[i],p[i+1]) for i in range(0,len(p),3)),0)
 def test_thread_wall_winding_faces_the_correct_side(self):
  for internal in [False,True]:
   p,idx=thread_mesh(4,2.8,internal);offset=32*6*8;a,b,c=[p[i*3:i*3+3] for i in idx[offset:offset+3]]
   u=[b[k]-a[k] for k in range(3)];v=[c[k]-a[k] for k in range(3)];n=[u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0]]
   radial=n[0]*a[0]+n[1]*a[1];self.assertLess(radial,0) if internal else self.assertGreater(radial,0)
if __name__=='__main__':unittest.main()
