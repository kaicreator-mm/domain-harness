import pathlib,sys,json,hashlib,zipfile,collections,subprocess
out,src,a3,b3,b2fix,b2=map(pathlib.Path,sys.argv[1:7])
out.mkdir();h='af94c6eddcce3b426fbb478c88ba7a93056cfa48'
base='examples/evolution/decision-model/'
mapping={'catalog':'catalog','repair':'repair-quote','air':'air-quality','water':'water-hardness','workshop':'workshop-planning','inventory':'inventory-fulfillment','order':'commercial-order','transport':'transport-logistics','education':'education-learning','support':'customer-support','energy':'energy-monitoring','compliance':'document-compliance'}
sha=lambda b:hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_bytes())
def put(n,x):
 p=out/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n');return {'path':n,'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())}
origSHA=sha(src.read_bytes());a3SHA=sha(a3.read_bytes());b3SHA=sha((b3/'manifest.json').read_bytes())
assert origSHA=='62c0485e018d63f9ce0357aca4251ae0736fb56d9dfced0c2836c5502ea7a17e'
assert a3SHA=='e35cf9d1767cb3fcbf7b7e57d6326bcf8cf72d0405c92e1071e190d252b6df55'
assert b3SHA=='74641d99323e0a6b8e53e5e5b715eb2e8e0da17762a2e465f20edc62e324c26c'
m3=read(b3/'manifest.json')
entries=[];domains=[]
with zipfile.ZipFile(a3) as a:
 for short,domain in mapping.items():
  path=base+'r55-'+short+'/family-plan.json';plan=json.loads(subprocess.check_output(['git','show',h+':'+path]));t=plan['splits']['train'];pilot=set(t['pilotIds'])
  prefix='domains/'+domain+'/';f3=json.loads(a.read(prefix+'family-plan-authoring.json'))
  old=json.loads(a.read(prefix+'prior-train-candidate-inputs.json'));r3=read(b3/domain/'inputs.json')
  prior=old+r3;used={x['family'] for x in prior};s3={f['id'] for f in f3['splits']['train']['families']}
  assert len(old)==1300 and len(r3)==500 and {x['family'] for x in r3}==s3 and len(used)==900
  bm=read(b3/domain/'manifest.json');assert sha((b3/domain/'manifest.json').read_bytes())==m3['domains'][domain]['manifestSha256'] and sha((b3/domain/'inputs.json').read_bytes())==bm['files']['inputs.json']['sha256']
  assert all(x['split']=='train' for x in prior) and len({x['id'] for x in prior})==1800
  candidates=[f for f in t['families'] if f['id'] not in used][:250];assert len(candidates)==250 and collections.Counter(f['language'] for f in candidates)=={'en':125,'zh':125}
  projection={k:v for k,v in f3.items() if k not in ['splits','authoringAssignment']};projection['splits']={'train':{'families':candidates,'cases':500}}
  projection['authoringAssignment']={'batch':'BATCH-004','trainOnly':True,'reservedPilotFamilies':150,'reservedB001Families':250,'reservedB002Families':250,'reservedB003Families':250,'assignedFamilies':250,'assignedCases':500,'status':'CANDIDATE_ONLY_NOT_SEALED','sourceHead':h}
  entries.append(put(prefix+'family-plan-authoring.json',projection));entries.append(put(prefix+'prior-train-candidate-inputs.json',prior))
  if prefix+'prior-train-candidate-host-worlds.json' in a.namelist():
   w0=json.loads(a.read(prefix+'prior-train-candidate-host-worlds.json'));w3=read(b3/domain/'host-worlds.json');assert sha((b3/domain/'host-worlds.json').read_bytes())==bm['files']['host-worlds.json']['sha256']
   worlds={**w0,**w3};assert set(worlds)=={x['id'] for x in prior};entries.append(put(prefix+'prior-train-candidate-host-worlds.json',worlds))
  domains.append({'domain':domain,'cases':500,'families':250,'first':candidates[0]['id'],'last':candidates[-1]['id'],'priorTrainCandidateCases':1800,'sourcePlanBlob':subprocess.check_output(['git','rev-parse',h+':'+path],text=True).strip(),'languageCounts':{'en':250,'zh':250},'stratumFamilyCounts':dict(collections.Counter(f['stratum'] for f in candidates))})
# Bind exact previously received B002-FIX, B003. No author status or business field rewriting.
fixes=[]
for name,root in [('BATCH-002-FIX',b2fix),('BATCH-003',b3)]:
 m=read(root/'manifest.json');d=read(root/'catalog'/'manifest.json');entry=m['domains']['catalog']
 assert sha((root/'catalog'/'manifest.json').read_bytes())==entry['manifestSha256']
 assert sha((root/'catalog'/'catalog.zip').read_bytes())==entry['zipSha256']
 with zipfile.ZipFile(root/'catalog'/'catalog.zip') as z:
  ref=json.loads(z.read('references.json'));assert len(ref)==500 and all(x['effects']=='NONE' for x in ref)
 fixes.append({'sourceBatch':name,'sourceRootManifestSHA256':sha((root/'manifest.json').read_bytes()),'sourceDomainManifestSHA256':entry['manifestSha256'],'sourceZipSHA256':entry['zipSha256'],'cases':500,'field':'effects','oldValue':'NONE','newValue':0,'preserveAllOtherFieldsAndFiles':True})
entries.append(put('catalog-effects-fix.json',{'newCases':0,'fixes':fixes,'ifProvenanceConflict':'REPORT_DO_NOT_RELABEL'}))
manifest={'schema':'dh-r55-gemini-b004-assignment/v1','referenceHead':h,'inputPackageSHA256':origSHA,'priorAssignmentSHA256':a3SHA,'b003RootSHA256':b3SHA,'batch':'BATCH-004','assignedCases':6000,'assignedFamilies':3000,'priorTrainCandidateCases':21600,'domains':domains,'files':entries,'heldout':'EXCLUDED','calDev':'EXCLUDED','priorCandidates':'UNSEALED_DEDUP_ONLY_NOT_TRAIN_AUTHORITY'}
(out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
target=out.parent/'B004-assignment-and-dedup.zip'
with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
 for f in sorted(out.rglob('*')):
  if f.is_file():z.write(f,f.relative_to(out))
with zipfile.ZipFile(target) as z:
 assert z.testzip() is None
 assert set(z.namelist())=={'manifest.json'}|{e['path'] for e in entries}
 for e in entries:
  raw=z.read(e['path']);assert sha(raw)==e['sha256'] and len(raw)==e['bytes']
  assert '/dev/' not in e['path'] and '/cal/' not in e['path']
print(json.dumps({'sha256':sha(target.read_bytes()),'bytes':target.stat().st_size,'files':len(entries)+1,'cases':6000,'families':3000,'priorCases':21600,'firstLast':[(x['domain'],x['first'],x['last']) for x in domains]},ensure_ascii=False))
