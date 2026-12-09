import pathlib,sys,json,hashlib,zipfile,collections,subprocess
out,a4,a5=map(pathlib.Path,sys.argv[1:4]);out.mkdir()
h='af94c6eddcce3b426fbb478c88ba7a93056cfa48'
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(a4.read_bytes())=='78fc41a3d9eb2903b945cac649c90a9682c08d440c174086826016edb8491a1e'
assert sha(a5.read_bytes())=='82dcc38307653b296e9dd4e4de5599377b9f2dd656f3b95f7f7bf2f4493ab473'
mapping={'catalog':'catalog','repair':'repair-quote','air':'air-quality','water':'water-hardness','workshop':'workshop-planning','inventory':'inventory-fulfillment','order':'commercial-order','transport':'transport-logistics','education':'education-learning','support':'customer-support','energy':'energy-monitoring','compliance':'document-compliance'}
entries=[];domains=[]
def put(n,x):
 p=out/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n');entries.append({'path':n,'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())})
with zipfile.ZipFile(a4) as z4,zipfile.ZipFile(a5) as z5:
 for z in [z4,z5]:
  for f in json.loads(z.read('manifest.json'))['files']:
   raw=z.read(f['path']);assert len(raw)==f['bytes'] and sha(raw)==f['sha256']
 for short,dom in mapping.items():
  p='examples/evolution/decision-model/r55-'+short+'/family-plan.json';t=json.loads(subprocess.check_output(['git','show',h+':'+p]))['splits']['train'];prefix='domains/'+dom+'/'
  prev=json.loads(z4.read(prefix+'prior-train-candidate-inputs.json'));f4=json.loads(z4.read(prefix+'family-plan-authoring.json'));f5=json.loads(z5.read(prefix+'family-plan-authoring.json'))
  used={x['family'] for x in prev};r4={f['id'] for f in f4['splits']['train']['families']};r5={f['id'] for f in f5['splits']['train']['families']}
  assert len(prev)==1800 and all(x['split']=='train' for x in prev) and len(used)==900 and len(r4)==len(r5)==250 and not(used&r4 or used&r5 or r4&r5)
  candidates=[f for f in t['families'] if f['id'] not in used|r4|r5]
  assert len(candidates)==100 and candidates[0]['id'].endswith('-1401') and candidates[-1]['id'].endswith('-1500') and collections.Counter(x['language'] for x in candidates)=={'en':50,'zh':50}
  pr={k:v for k,v in f5.items() if k not in ['splits','authoringAssignment']}
  pr['splits']={'train':{'families':candidates,'cases':200}}
  pr['authoringAssignment']={'batch':'BATCH-006','trainOnly':True,'assignedFamilies':100,'assignedCases':200,'status':'CONDITIONAL_B004_B005_COMPLETE_REQUIRED','sourceHead':h}
  put(prefix+'family-plan-authoring.json',pr);put(prefix+'required-prior-families.json',{'BATCH-004':sorted(r4),'BATCH-005':sorted(r5),'requiredCases':1000,'actualDeliveryHashesRequired':True})
  domains.append({'domain':dom,'families':100,'cases':200,'first':candidates[0]['id'],'last':candidates[-1]['id'],'sourcePlanBlob':subprocess.check_output(['git','rev-parse',h+':'+p],text=True).strip()})
m={'schema':'dh-r55-gemini-b006-reservation/v1','status':'CONDITIONAL_B004_B005_COMPLETE_REQUIRED','referenceHead':h,'batch':'BATCH-006','assignedCases':2400,'assignedFamilies':1200,'previousAvailableTrainCases':21600,'requiredB004B005Cases':12000,'requiredPriorCases':33600,'unassignedTrainSlotsAfterReservation':0,'actualB004B005DeliveryHashes':'NOT_VERIFIED_DO_NOT_INVENT','priorAssignmentSHA256':sha(a5.read_bytes()),'domains':domains,'files':entries,'calDev':'EXCLUDED','heldout':'EXCLUDED'}
(out/'manifest.json').write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n')
zpath=out.parent/'B006-conditional-assignment.zip'
with zipfile.ZipFile(zpath,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
 for f in sorted(out.rglob('*')):
  if f.is_file():z.write(f,f.relative_to(out))
with zipfile.ZipFile(zpath) as z:
 assert z.testzip() is None and set(z.namelist())=={'manifest.json'}|{x['path'] for x in entries}
 for f in entries:
  raw=z.read(f['path']);assert len(raw)==f['bytes'] and sha(raw)==f['sha256']
print(json.dumps({'sha256':sha(zpath.read_bytes()),'bytes':zpath.stat().st_size,'files':len(entries)+1,'casesReserved':2400,'requiredPriorCases':33600,'remainingTrainSlots':0}))
