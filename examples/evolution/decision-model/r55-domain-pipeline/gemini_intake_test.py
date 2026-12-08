import pathlib, tempfile, zipfile, json, copy, sys
from gemini_intake import *
archive=pathlib.Path(sys.argv[1]);positive=negative=0
def write(p,v):
 p.write_bytes((json.dumps(v,ensure_ascii=False)+'\n').encode() if not isinstance(v,bytes) else v)
def manifest(p,domain,plan):
 files={x.name:sha(x.read_bytes()) for x in p.iterdir() if x.is_file() and x.name!='manifest.json'}
 write(p/'manifest.json',{'referenceHead':HEAD,'domain':domain,'scopeId':plan['scopeId'],'batch':BATCH,'files':files})
with tempfile.TemporaryDirectory() as td,zipfile.ZipFile(archive) as z:
 root=pathlib.Path(td);meta=strict(z.read('manifest.json'))
 for d in meta['domains']:
  domain=d['domain'];p=root/domain;p.mkdir();plan,old,refs=load_source(z,domain)
  # Deliberate rebind of existing train pair to unused same-stratum/language slot; must be flagged, not new data.
  first=old[0];f=next(x for x in plan['splits']['train']['families'] if x['stratum']==first['stratum'] and x['language']==first['language'])
  rows=copy.deepcopy([x for x in old if x['family']==first['family']]);rr=copy.deepcopy([x for x in refs if x['family']==first['family']]);assert len(rows)==len(rr)==2
  idmap={x['id']:f['id']+'-'+x['id'].rsplit('-',1)[1] for x in rows}
  for x in rows+rr:x['id']=idmap[x['id']];x['family']=f['id']
  for x in rows:x['lineage']=f['lineage']
  write(p/'inputs.json',rows);write(p/'references.json',rr)
  w='domains/'+domain+'/existing-train-host-worlds.json'
  if w in z.namelist():
   ow=strict(z.read(w));write(p/'host-worlds.json',{v:ow[k] for k,v in idmap.items()})
  for n in REQUIRED-{'inputs.json','references.json','generation-method.md'}:write(p/n,{'technicalFixture':True})
  write(p/'generation-method.md',b'Deliberate duplicate fixture; no actual new data.\n');manifest(p,domain,plan)
  r=inspect_domain(z,domain,p);assert r['cases']==2 and len(r['exactDuplicateRiskIds'])==2 and r['dispatch'] is False;positive+=1
  original=(p/'inputs.json').read_bytes()
  # Hash failure and out-of-slot failure tested per domain.
  (p/'inputs.json').write_bytes(original+b' ');
  try:inspect_domain(z,domain,p);raise AssertionError('HASH_BYPASS')
  except ValueError as e:assert 'FILE_HASH' in str(e);negative+=1
  bad=copy.deepcopy(rows);bad[0]['family']=first['family'];write(p/'inputs.json',bad);manifest(p,domain,plan)
  try:inspect_domain(z,domain,p);raise AssertionError('SLOT_BYPASS')
  except ValueError as e:assert 'UNASSIGNED_SLOT' in str(e);negative+=1
  (p/'inputs.json').write_bytes(original);manifest(p,domain,plan)
 r=inspect_batch(archive,root);assert r['cases']==24 and r['admitted']==0 and len(r['domains'])==12
 try:strict(b'{"x":1,"x":2}');raise AssertionError('DUPLICATE_KEY_BYPASS')
 except ValueError:negative+=1
 print(json.dumps({'schema':'dh-r55-gemini-intake-technical/v1','status':'TEST_FIXTURES_ONLY','domains':positive,'fixtureCases':24,'negativeGuards':negative,'actualExternalCases':0,'admitted':0,'dispatch':False,'heldout':'NOT_READ'},indent=2))
