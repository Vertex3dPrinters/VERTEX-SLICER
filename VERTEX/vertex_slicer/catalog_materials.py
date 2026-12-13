"""Import single-tool FFF materials from pinned system profiles, without printer macros."""
from pathlib import Path
import configparser,re,collections,functools,hashlib
def read(path):
 c=configparser.ConfigParser(interpolation=None,strict=False)
 c.read(path,encoding='utf-8-sig')
 raw={k[9:]:dict(c[k]) for k in c if k.startswith('filament:')}
 @functools.lru_cache(None)
 def resolve(name):
  d={}
  for n in raw[name].get('inherits','').split(';'):
   if n.strip():d.update(resolve(n.strip()))
  d.update(raw[name])
  return d
 return {name:resolve(name) for name in raw if not name.startswith('*')}
def split(n):return n.partition('@')[0].strip()

import json
DATA=Path(__file__).parent/'stable298/filaments'
FILES={'PrusaResearch.ini':'ba77f0f24c25059086369dc1b2468e87f29df9864f7d8bc012ee4442da0873a1',
       'Templates.ini':'6ecbd20a6a60e2b738c697ef0d58ecb0013876e585fc857e0110f678d8c9fbf5',
       'Templates298.ini':'342c96ead2903d7a45454fd728637ce8826639238921c12a1ff39c95e356f943'}
SIZES=('0.25','0.4','0.6','0.8')
BRAND='Vertex 3D Polymers'
# Upper bounds for untested materials in mm3/s. A lower manufacturer value always wins.
FLOWS={}
for types,limits in [
 ('PLA',(5,12,15,15)),('PETG PCTG CPE PET NGEN EDGE',(4,8,11,13)),
 ('ABS ASA HIPS',(4,9,10,11)),('FLEX PEBA',(1,2.4,3.2,3.6)),
 ('PC PA PP IGLIDUR',(2,5,6,7)),('PVA BVOH PVB',(1.5,3,4,4.5)),
 ('METAL',(1,2,3,3.5))]:
 for t in types.split():FLOWS[t]=limits

KEYS=set('''filament_vendor filament_type filament_diameter filament_density filament_cost
filament_colour filament_spool_weight filament_soluble filament_abrasive extrusion_multiplier
temperature first_layer_temperature bed_temperature first_layer_bed_temperature
cooling min_fan_speed max_fan_speed fan_always_on bridge_fan_speed disable_fan_first_layers
fan_below_layer_time full_fan_speed_layer min_print_speed slowdown_below_layer_time
filament_retract_length filament_retract_speed filament_deretract_speed filament_retract_lift
filament_retract_before_travel filament_retract_before_wipe filament_wipe filament_retract_layer_change
filament_shrinkage_compensation_xy filament_shrinkage_compensation_z'''.split())
def visible(n):
 return n.removeprefix('Prusament ').replace('Prusa ','Classic ',1) if n.startswith(('Prusa ','Prusament ')) else n

def material_catalog(sections):
 for file,sha in FILES.items():
  assert hashlib.sha256((DATA/file).read_bytes()).hexdigest()==sha,file
 sources=[read(DATA/f) for f in FILES]
 main=sources[0]
 names=sorted({split(k) for src in sources for k in src})
 assert len(names)==301
 # Retain previously qualified profiles, including special 0.8 mm layer restrictions.
 for name,d in sections:
  if name.startswith('filament:'):
   d['alias']=name[9:].split(' - VERTEX ')[0]
   d['filament_vendor']=BRAND
 report={}
 for name in names:
  alias=visible(name)
  assert not any(c in alias for c in '[];=@')
  if name in ('Prusament PETG','Prusament PLA'):
   report[name]={'validated':True}
   continue
  rows=report[name]={}
  for j,n in enumerate(SIZES):
   # First use nozzle-specific MK3 presets, then unqualified MK3 and templates.
   # Nextruder alternatives supply thermal and cooling data only.
   candidates=[(main,name+' @'+n+' nozzle'),(main,name)]
   candidates.extend((a,name) for a in sources[1:])
   for variant in ('XL','MK4S','MK4','PG','COREONE'):
    candidates.extend((main,name+' @'+variant+s) for s in (' '+n,''))
   if name=='Generic PVA' and n=='0.4':
    candidates.append((main,'Generic PVA @COREONEINDX HF0.4'))
   match=next(((key,a[key]) for a,key in candidates if key in a),None)
   if not match:
    rows[n]='specialized printer only'
    continue
   key,orig=match
   t=orig['filament_type']
   if (t not in FLOWS or any(float(orig[k])>limit for k,limit in [
       ('temperature',290),('first_layer_temperature',290),('bed_temperature',115),('first_layer_bed_temperature',115)])
       or float(orig.get('chamber_minimal_temperature',0))>0):
    rows[n]='thermal requirements'
    continue
   abrasive=orig.get('filament_abrasive')=='1' or bool(re.search(r'carbon|glass fiber|(?:^|[- +])(?:CF|GF)(?:\d|\b)|glow|magnetite|bronze|copper|steelfill|metal|esd|mineral|galaxy',name,re.I))
   filled=abrasive or bool(re.search(r'wood|cork|flax|vibers|buzzed|wound up',name,re.I))
   cond=orig.get('compatible_printers_condition','').replace(' ','')
   minimum=max([float(x) for x in re.findall(r'nozzle_diameter\[0\]>=([0-9.]+)',cond)]+[.4 if name=='Würth ASA GF15' else .6 if filled else .4 if t in ('FLEX','PEBA') else .25])
   if float(n)<minimum or (name=='Würth ASA GF15' and n!='0.4') or ('nozzle_diameter[0]!='+n in cond and n!='0.8'):
    rows[n]='nozzle restriction'
    continue
   if 'nozzle_diameter[0]!=0.8' in cond and n=='0.8':
    # Do not extend an exclusion unless a normal-flow alternative exists.
    alt=next((x for x in [name+' @XL 0.8',name+' @MK4S 0.8'] if x in main),None)
    if not alt:
     rows[n]='nozzle restriction'
     continue
   limit=FLOWS[t][j]
   if filled:limit=min(limit,5 if n=='0.6' else 6)
   source_flow=float(orig['filament_max_volumetric_speed'])
   if source_flow>0:limit=min(limit,source_flow)
   assert 0<limit<=15
   profile=f'{alias} @VERTEX {n} mm'
   data={k:v for k,v in orig.items() if k in KEYS}
   if data['filament_vendor']=='Prusa Polymers':data['filament_vendor']=BRAND
   if data['filament_vendor']=='Made for Prusa':data['filament_vendor']='Classic'
   if '@COREONEINDX' in key or key.endswith(('XL','MK4','MK4S','PG','COREONE')) or re.search(r'@(XL|MK4|MK4S|PG|COREONE) ',key):
    data={k:v for k,v in data.items() if not k.startswith(('filament_retract','filament_deretract','filament_wipe'))}
   if 'filament_colour' not in data:data['filament_colour']='#70BF37'
   data.update(alias=alias,filament_settings_id=profile,
       compatible_printers_condition=f'(printer_model=="VERTEX_XL" or printer_model=="VERTEX_L") and nozzle_diameter[0]=={n} and ! single_extruder_multi_material',
       filament_max_volumetric_speed=f'{limit:g}',start_filament_gcode='M900 K0',end_filament_gcode='',
       filament_notes='VERTEX 3D - '+alias+f' - {n} mm - {limit:g} mm3/s. Perfil inicial sin ensayo fisico.'+(' Usar boquilla resistente al desgaste.' if abrasive else ''))
   if filled:data['compatible_prints_condition']='layer_height >= 0.2'
   if abrasive:data['filament_abrasive']='1'
   sections.append(('filament:'+profile,data))
   rows[n]={'base':key,'source_flow':source_flow,'flow':limit,'type':t,'abrasive':abrasive}
 assert len(dict(sections))==len(sections)
 skipped=[name for name,rows in report.items() if not rows.get('validated') and not any(isinstance(v,dict) for v in rows.values())]
 print('Catalog:',len(names)-len(skipped),'of',len(names),'materials. Unavailable:',skipped)
 return report
