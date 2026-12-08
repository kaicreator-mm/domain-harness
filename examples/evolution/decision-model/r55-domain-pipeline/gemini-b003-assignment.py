import pathlib,sys,json,hashlib,zipfile,collections,subprocess
out,src,a2,b1,b2=map(pathlib.Path,sys.argv[1:6])
out.mkdir();h='af94c6eddcce3b426fbb478c88ba7a93056cfa48'
base='examples/evolution/decision-model/'
mapping={'catalog':'catalog','repair':'repair-quote','air':'air-quality','water':'water-hardness','workshop':'workshop-planning','inventory':'inventory-fulfillment','order':'commercial-order','transport':'transport-logistics','education':'education-learning','support':'customer-support','energy':'energy-monitoring','compliance':'document-compliance'}
sha=lambda b:hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_bytes())
def put(n,x):
 p=out/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n');return {'path':n,'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())}
origSHA=sha(src.read_bytes());a2SHA=sha(a2.read_bytes());b1SHA=sha((b1/'manifest.json').read_bytes());b2SHA=sha((b2/'manifest.json').read_bytes())
assert origSHA=='62c0485e018d63f9ce0357aca4251ae0736fb56d9dfced0c2836c5502ea7a17e'
assert a2SHA=='248c68eae071c8f9e7cc617abc344546544f80c0cbc492c7c65da0af5a47bfee'
assert b1SHA=='5b8be082ebbbc6acde41443c4bf978585c54784c76b5c1624dfd07580f0b9e5f'
assert b2SHA=='7f4d54b85387d321b71660f4919a59996365505ec9feece126cf8e3f3366f86c'
m1=read(b1/'manifest.json');m2=read(b2/'manifest.json')
entries=[];domains=[]
with zipfile.ZipFile(src) as z,zipfile.ZipFile(a2) as a:
 for short,domain in mapping.items():
  path=base+'r55-'+short+'/family-plan.json';plan=json.loads(subprocess.check_output(['git','show',h+':'+path]));t=plan['splits']['train'];pilot=set(t['pilotIds'])
  prefix='domains/'+domain+'/';f1=json.loads(z.read(prefix+'family-plan-authoring.json'));f2=json.loads(a.read(prefix+'family-plan-authoring.json'));s1={f['id'] for f in f1['splits']['train']['families']};s2={f['id'] for f in f2['splits']['train']['families']}
  assert len(pilot)==150 and len(s1)==len(s2)==250 and not (pilot&s1 or pilot&s2 or s1&s2)
  old=json.loads(z.read(prefix+'existing-train-inputs.json'));r1=read(b1/domain/'inputs.json');r2=read(b2/domain/'inputs.json')
  assert len(old)==300 and {x['family'] for x in old}==pilot
  assert len(r1)==len(r2)==500 and {x['family'] for x in r1}==s1 and {x['family'] for x in r2}==s2
  assert sha((b1/domain/'inputs.json').read_bytes())==m1['files'][domain+'/inputs.json']['sha256']
  bm=read(b2/domain/'manifest.json');assert sha((b2/domain/'manifest.json').read_bytes())==m2['domains'][domain]['manifestSha256'] and sha((b2/domain/'inputs.json').read_bytes())==bm['files']['inputs.json']['sha256']
  prior=old+r1+r2;assert all(x['split']=='train' for x in prior) and len(set(x['id'] for x in prior))==1300
  candidates=[f for f in t['families'] if f['id'] not in pilot|s1|s2][:250];assert len(candidates)==250 and collections.Counter(f['language'] for f in candidates)=={'en':125,'zh':125}
  assert not {f['id'] for f in candidates}&(pilot|s1|s2)
  projection={k:v for k,v in f1.items() if k not in ['splits','authoringAssignment']};projection['splits']={'train':{'families':candidates,'cases':500}}
  projection['authoringAssignment']={'batch':'BATCH-003','trainOnly':True,'reservedPilotFamilies':150,'reservedB001Families':250,'reservedB002Families':250,'assignedFamilies':250,'assignedCases':500,'status':'CANDIDATE_ONLY_NOT_SEALED','sourceHead':h}
  entries.append(put(prefix+'family-plan-authoring.json',projection));entries.append(put(prefix+'prior-train-candidate-inputs.json',prior))
  if prefix+'existing-train-host-worlds.json' in z.namelist():
   w0=json.loads(z.read(prefix+'existing-train-host-worlds.json'));w1=read(b1/domain/'host-worlds.json');w2=read(b2/domain/'host-worlds.json')
   assert sha((b1/domain/'host-worlds.json').read_bytes())==m1['files'][domain+'/host-worlds.json']['sha256']
   assert sha((b2/domain/'host-worlds.json').read_bytes())==bm['files']['host-worlds.json']['sha256']
   worlds={**w0,**w1,**w2};assert set(worlds)=={x['id'] for x in prior};entries.append(put(prefix+'prior-train-candidate-host-worlds.json',worlds))
  domains.append({'domain':domain,'cases':500,'families':250,'first':candidates[0]['id'],'last':candidates[-1]['id'],'priorTrainCandidateCases':1300,'sourcePlanBlob':subprocess.check_output(['git','rev-parse',h+':'+path],text=True).strip(),'languageCounts':{'en':250,'zh':250},'stratumFamilyCounts':dict(collections.Counter(f['stratum'] for f in candidates))})
# This is a metadata correction request only. No labels or dev references included.
entries.append(put('b002-fix-catalog.json',{'batch':'BATCH-002-FIX','domain':'catalog','newCases':0,'sourceRootManifestSHA256':b2SHA,'sourceDomainManifestSHA256':m2['domains']['catalog']['manifestSha256'],'sourceZipSHA256':m2['domains']['catalog']['zipSha256'],'expectedOldReferenceStatus':'IMPLEMENTER_CANDIDATE_NOT_SEALED','requiredReferenceStatus':'CANDIDATE_SYNTHETIC_RULE_ORACLE_NOT_SEALED','casesAffected':500,'preserveAllOtherBusinessFields':True,'ifProvenanceDoesNotSupportStatus':'REPORT_CONFLICT_DO_NOT_RELABEL'}))
manifest={'schema':'dh-r55-gemini-b003-assignment/v1','referenceHead':h,'inputPackageSHA256':origSHA,'priorAssignmentSHA256':a2SHA,'b001RootSHA256':b1SHA,'b002RootSHA256':b2SHA,'batch':'BATCH-003','assignedCases':6000,'assignedFamilies':3000,'priorTrainCandidateCases':15600,'domains':domains,'files':entries,'heldout':'EXCLUDED','calDev':'EXCLUDED','priorCandidates':'UNSEALED_DEDUP_ONLY_NOT_TRAIN_AUTHORITY'}
(out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
target=out.parent/'B003-assignment-and-dedup.zip'
with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
 for f in sorted(out.rglob('*')):
  if f.is_file():z.write(f,f.relative_to(out))
with zipfile.ZipFile(target) as z:
 assert z.testzip() is None
 assert set(z.namelist())=={'manifest.json'}|{e['path'] for e in entries}
 for e in entries:
  raw=z.read(e['path']);assert sha(raw)==e['sha256'] and len(raw)==e['bytes']
  assert '/dev/' not in e['path'] and '/cal/' not in e['path']
print(json.dumps({'sha256':sha(target.read_bytes()),'bytes':target.stat().st_size,'files':len(entries)+1,'cases':6000,'families':3000,'priorCases':15600,'firstLast':[(x['domain'],x['first'],x['last']) for x in domains]},ensure_ascii=False))
