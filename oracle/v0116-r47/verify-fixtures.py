"""Independent data calculation and structural validation only, never product qualification."""
import json, pathlib, hashlib, collections, struct, zlib, math, datetime, itertools
P=pathlib.Path(__file__).parent
def get(n):return json.loads((P/n).read_text())
def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def check_profile(prof):
 x=prof['limits'];assert len(x)==29
 assert prof['digest']==sha(b'dh-store-policy-v1\0'+canonical(x))
 assert x['maxReturnItems']<=x['maxExaminedItems'] and x['maxReconcileSubjectsPerCall']<=x['maxReturnItems']
 assert x['maxRecordBytes']<=x['maxLocalMemoryBytes']<=x['maxPayloadBytes']<=x['maxPhysicalBytes']
 assert x['maxRuns']<=x['maxStageSubjects'] and x['busyTimeoutMs']<=x['localOperationMs']
 assert all(type(v)==int and v>0 for v in x.values())
profiles=get('profiles.json')
for k in ['default','low','high']:check_profile(profiles[k])
assert profiles['high']['limits']['maxRecordBytes']>65536>profiles['low']['limits']['maxRecordBytes']
assert profiles['qualification']=={'runs':100,'memory_records':1000,'cycles':20,'threshold_ms':{'local':2000,'page':5000,'maintenance':60000,'observation':10000}}
fixtures=get('fixtures.json');meta=get('fixture-contract.json')
assert len(fixtures)==meta['domain_fixtures']==len({x['id'] for x in fixtures})
assert len({x['case'] for x in fixtures})==meta['cases']
assert sum(len(x['perturbations']) for x in fixtures)==meta['variant_instances']
counts=collections.Counter()
for x in fixtures:
 assert x['status']=='NOT_RUN'
 assert x['expected_predicates'] and len(x['perturbations'])==len({v['variant'] for v in x['perturbations']})
 assert x['common']['foreign_scope']!=x['common']['scope']
 assert x['common']['child_keys'][0]!=x['common']['child_keys'][1]
 assert x['common']['publication_revision']!=x['common']['run_revision']
 assert x['common']['clock_rollback_ms']<x['common']['initial_wall_ms']<x['common']['deadline_ms']<x['common']['expired_wall_ms']
 b=x['business'];i=b['inputs'];e=b['expected'];d=x['domain']
 if d=='catalog':
  c=i['command'];payload=sha(json.dumps([i['principal'],c['tenant'],c['resource'],'reserve',c['version'],c['quantity']],separators=(',',':')).encode())
  assert e['receipt']['digest']==sha(json.dumps([payload,c['grant']],separators=(',',':')).encode())
  assert e['receipt']['remaining']+c['quantity']==i['stock'] and e['receipt']['version']==c['version']+1
  assert e['quote_cost']==int(i['confirmed_quantity_bigint'])*i['unit_price'] and i['corrected_budget']<e['quote_cost']<=i['current_budget']
 elif d=='repair':
  q=i['request']['demand'];choices=[]
  for o in i['offers']['offers']:
   for k in range(o['minPacks'],o['maxPacks']+1):
    units=k*o['pack'];cost=k*o['price']+o['ship']
    if q<=units<=q+3 and cost<=2000 and o['days']<=2:choices.append((cost,o['days'],o['id'],k,units))
  c=min(choices);p=e['purchase'];assert c==(p['cost'],p['days'],p['id'],p['packs'],p['units'])
  tasks=i['tasks'];feasible=[]
  for a,b in itertools.product(range(12),repeat=2):
   if a>=p['days'] and b>=a+tasks[0]['duration'] and b+tasks[1]['duration']<=12:feasible.append((b+tasks[1]['duration'],a,b))
  optimum=min(feasible);assert optimum==(e['makespan'],e['starts']['inspect'],e['starts']['finish'])
  assert datetime.datetime.fromisoformat(i['deadline'].replace('Z','+00:00')).tzinfo is not None
 elif d=='media':
  assert len(set(e['original_digests']))==2
  for a in i['asset_pair']:
   raw=(P/a['file']).read_bytes();assert sha(raw)==a['sha256'] and len(raw)==a['bytes'] and raw[:8]==b'\x89PNG\r\n\x1a\n'
   assert struct.unpack('>II',raw[16:24])==(a['width'],a['height'])
   off=8
   while off<len(raw):
    n=struct.unpack('>I',raw[off:off+4])[0];chunk=raw[off+4:off+8+n];crc=struct.unpack('>I',raw[off+8+n:off+12+n])[0]
    assert zlib.crc32(chunk)&0xffffffff==crc;off+=12+n
   assert off==len(raw)
 elif d.startswith('consumer-'):
  n=int(i['quantity']);k=math.ceil(n/i['capacity'])
  assert e['batches']==k and e['initial_charge']==k*i['unit_fee'] and e['maintenance_charge']==k*(i['unit_fee']+i['maintenance_extra_per_unit'])
 else:raise AssertionError(d)
 for v in x['perturbations']:
  p=v['delta']
  if 'active_ms_initial' in p:assert p['normal_remaining']==p['active_ms_initial']-p['used_ms'] and p['crash_remaining']==p['active_ms_initial']-p['reserved_ms']
  if p.get('canonical_record_bytes'):assert p['canonical_record_bytes'] in [24576,24577,98304,98305]
 counts[d]+=1
print(json.dumps({'result':'PASS_FIXTURE_DATA_AND_ARITHMETIC_ONLY','case_count':meta['cases'],'domain_fixtures':len(fixtures),'variant_instances':meta['variant_instances'],'domain_counts':dict(counts),'profile_count':3,'product_oracles':'NOT_RUN'},sort_keys=True))
