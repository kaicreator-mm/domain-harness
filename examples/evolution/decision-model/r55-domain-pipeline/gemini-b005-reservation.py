import pathlib,sys,json,hashlib,zipfile,collections,subprocess
out,a4=map(pathlib.Path,sys.argv[1:3]);out.mkdir()
h='af94c6eddcce3b426fbb478c88ba7a93056cfa48'
base='examples/evolution/decision-model/'
mapping={'catalog':'catalog','repair':'repair-quote','air':'air-quality','water':'water-hardness','workshop':'workshop-planning','inventory':'inventory-fulfillment','order':'commercial-order','transport':'transport-logistics','education':'education-learning','support':'customer-support','energy':'energy-monitoring','compliance':'document-compliance'}
sha=lambda b:hashlib.sha256(b).hexdigest()
assert sha(a4.read_bytes())=='78fc41a3d9eb2903b945cac649c90a9682c08d440c174086826016edb8491a1e'
entries=[];domains=[]
def put(n,x):
 p=out/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n');return {'path':n,'bytes':p.stat().st_size,'sha256':sha(p.read_bytes())}
with zipfile.ZipFile(a4) as z:
 m=json.loads(z.read('manifest.json'));assert m['batch']=='BATCH-004' and m['assignedCases']==6000
 for x in m['files']:
  v=z.read(x['path']);assert sha(v)==x['sha256'] and len(v)==x['bytes']
 for short,d in mapping.items():
  path=base+'r55-'+short+'/family-plan.json';p=json.loads(subprocess.check_output(['git','show',h+':'+path]));t=p['splits']['train'];prefix='domains/'+d+'/'
  old=json.loads(z.read(prefix+'prior-train-candidate-inputs.json'));f4=json.loads(z.read(prefix+'family-plan-authoring.json'))
  oldFamilies={x['family'] for x in old};reserved={x['id'] for x in f4['splits']['train']['families']}
  assert len(old)==1800 and all(x['split']=='train' for x in old) and len({x['id'] for x in old})==1800 and len(oldFamilies)==900 and len(reserved)==250 and not oldFamilies&reserved
  pool=[x for x in t['families'] if x['id'] not in oldFamilies|reserved];assert len(pool)==350
  cand=pool[:250];assert collections.Counter(x['language'] for x in cand)=={'en':125,'zh':125}
  assert cand[0]['id'].endswith('-1151') and cand[-1]['id'].endswith('-1400')
  projection={k:v for k,v in f4.items() if k not in ['splits','authoringAssignment']};projection['splits']={'train':{'families':cand,'cases':500}}
  projection['authoringAssignment']={'batch':'BATCH-005','trainOnly':True,'reservedPilotFamilies':150,'reservedB001ThroughB004Families':1000,'assignedFamilies':250,'assignedCases':500,'status':'RESERVED_CONDITIONAL_B004_DELIVERY_REQUIRED','sourceHead':h}
  entries.append(put(prefix+'family-plan-authoring.json',projection))
  entries.append(put(prefix+'b004-required-families.json',{'families':sorted(reserved),'cases':500,'mustBindActualDeliveryHashes':True}))
  domains.append({'domain':d,'cases':500,'families':250,'first':cand[0]['id'],'last':cand[-1]['id'],'sourcePlanBlob':subprocess.check_output(['git','rev-parse',h+':'+path],text=True).strip(),'priorTrainCandidateCasesAvailable':1800,'b004RequiredCases':500,'remainingUnassignedTrainFamilies':100})
manifest={'schema':'dh-r55-gemini-b005-reservation/v1','status':'RESERVED_CONDITIONAL_B004_DELIVERY_REQUIRED','referenceHead':h,'inputPackageSHA256':'62c0485e018d63f9ce0357aca4251ae0736fb56d9dfced0c2836c5502ea7a17e','priorAssignmentSHA256':sha(a4.read_bytes()),'batch':'BATCH-005','assignedCases':6000,'assignedFamilies':3000,'priorTrainCandidateCasesAvailable':21600,'b004RequiredCases':6000,'b004DeliverySHA256':'NOT_RECEIVED_DO_NOT_INVENT','domains':domains,'files':entries,'heldout':'EXCLUDED','calDev':'EXCLUDED'}
(out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
target=out.parent/'B005-conditional-assignment.zip'
with zipfile.ZipFile(target,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
 for f in sorted(out.rglob('*')):
  if f.is_file():z.write(f,f.relative_to(out))
with zipfile.ZipFile(target) as z:
 assert z.testzip() is None and set(z.namelist())=={'manifest.json'}|{x['path'] for x in entries}
 for x in entries:
  b=z.read(x['path']);assert sha(b)==x['sha256'] and len(b)==x['bytes']
print(json.dumps({'sha256':sha(target.read_bytes()),'bytes':target.stat().st_size,'files':len(entries)+1,'casesReserved':6000,'priorAvailable':21600,'b004Required':6000,'remainingUnassignedTrainCases':2400}))
