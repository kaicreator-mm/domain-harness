import pathlib,sys,json,hashlib,zipfile,subprocess,concurrent.futures,collections
import gemini_intake as base
from gemini_intake import strict,sha,require,inspect_domain,HEAD,ZIP_SHA
p,source,assignment,a4,b4,b5=map(pathlib.Path,sys.argv[1:7]);out=p/'verified';out.mkdir(exist_ok=True)
ASSIGN='ca6183c7a05ea34ebc06683b819703db392bdf84fbe5184558fa9c43e3f6e0d4'
require(sha(source.read_bytes())==ZIP_SHA and sha(assignment.read_bytes())==ASSIGN,'SOURCE')
require(sha(a4.read_bytes())=='78fc41a3d9eb2903b945cac649c90a9682c08d440c174086826016edb8491a1e','PRIOR_ASSIGNMENT')
prior=strict((b4/'intake-receipt.json').read_bytes());priorRoot=strict((b4/'manifest.json').read_bytes())
require(prior['byteVerifiedCases']==prior['structuralCases']==6000 and prior['root']['sha256']==sha((b4/'manifest.json').read_bytes()),'B004_VERIFIED')
prior5=strict((b5/'intake-receipt.json').read_bytes());prior5Root=strict((b5/'manifest.json').read_bytes())
require(prior5['byteVerifiedCases']==prior5['structuralCases']==6000 and prior5['root']['sha256']==sha((b5/'manifest.json').read_bytes()),'B005_VERIFIED')
priorZip=zipfile.ZipFile(a4)
index=strict((p/'index.json').read_bytes())
def select(name,want=None,size=None):
 for x in sorted([x for x in index if x['Path']==name and (size is None or x['Size']==size)],key=lambda x:x['ModTime'],reverse=True):
  q=p/('id-'+x['ID'])
  if not q.exists():subprocess.run(['rclone','backend','copyid','bba_gdrive:',x['ID'],':local:'+str(q)],check=True,timeout=60,capture_output=True)
  b=q.read_bytes();require(len(b)==x['Size'] and hashlib.md5(b).hexdigest()==x['Hashes']['md5'],'DRIVE_BYTES')
  if want is None or sha(b)==want:return b,{'id':x['ID'],'path':name,'sha256':sha(b),'bytes':len(b)}
 raise ValueError('NO_EXACT_VERSION:'+name)
rb,ri=select('manifest.json');r=strict(rb)
require(r['referenceHead']==HEAD and r['batchId']=='BATCH-006' and r['split']=='train' and r['provenance']['inputPackageSha256']==ZIP_SHA and r['provenance']['b006AssignmentPackageSha256']==ASSIGN and r['totalNewCases']==2400 and r['totalNewFamilies']==1200 and r['priorVerifiedTrainCases']==33600,'ROOT')
require(r['provenance']['b004RootManifestSha256']==prior['root']['sha256'] and r['provenance']['b005RootManifestSha256']==prior5['root']['sha256'] and r['provenance']['b003VisibleCleanRootManifestSha256']=='f8dddf9ea23afe54208c7825208c1fc5b4f575f7f35f8af424475999d8a067a7','PRIOR_ROOT_BIND')
sb,si=select('summary.json',r['summarySha256']);summary=strict(sb);require(summary['batchId']=='BATCH-006' and summary['counts']['newCases']==2400 and summary['counts']['priorVerifiedTrainCases']==33600 and summary['provenance']==r['provenance'],'SUMMARY')
(out/'manifest.json').write_bytes(rb);(out/'summary.json').write_bytes(sb)
with zipfile.ZipFile(assignment) as a:
 assignmentManifest=strict(a.read('manifest.json'));require(set(r['domains'])=={d['domain'] for d in assignmentManifest['domains']},'DOMAINS')
class Projection:
 def __init__(self,z,a):self.z=z;self.a=a
 def namelist(self):return self.z.namelist()
 def read(self,n):
  if n.endswith('/family-plan-authoring.json'):return self.a.read(n)
  if n.endswith('/existing-train-inputs.json'):
   dom=n.split('/')[1];old=strict(priorZip.read(n.replace('existing-train-inputs.json','prior-train-candidate-inputs.json')));raw=(b4/dom/'inputs.json').read_bytes();dm=strict((b4/dom/'manifest.json').read_bytes());require(sha(raw)==dm['files']['inputs.json']['sha256'] and sha((b4/dom/'manifest.json').read_bytes())==priorRoot['domains'][dom]['manifestSha256'],'PRIOR_INPUTS')
   raw5=(b5/dom/'inputs.json').read_bytes();dm5=strict((b5/dom/'manifest.json').read_bytes());require(sha(raw5)==dm5['files']['inputs.json']['sha256'] and sha((b5/dom/'manifest.json').read_bytes())==prior5Root['domains'][dom]['manifestSha256'],'PRIOR5_INPUTS');rows=old+strict(raw)+strict(raw5);require(len(rows)==2800 and all(x['split']=='train' for x in rows) and len({x['id'] for x in rows})==2800,'PRIOR_ROWS');return json.dumps(rows).encode()
  if n.endswith('/existing-train-host-worlds.json'):
   dom=n.split('/')[1];old=strict(priorZip.read(n.replace('existing-train-host-worlds.json','prior-train-candidate-host-worlds.json')));raw=(b4/dom/'host-worlds.json').read_bytes();dm=strict((b4/dom/'manifest.json').read_bytes());require(sha(raw)==dm['files']['host-worlds.json']['sha256'],'PRIOR_WORLDS');new=strict(raw);require(not set(old)&set(new),'PRIOR_WORLD_OVERLAP');raw5=(b5/dom/'host-worlds.json').read_bytes();dm5=strict((b5/dom/'manifest.json').read_bytes());require(sha(raw5)==dm5['files']['host-worlds.json']['sha256'],'PRIOR5_WORLDS');new5=strict(raw5);require(not(set(old)|set(new))&set(new5),'PRIOR5_WORLD_OVERLAP');return json.dumps({**old,**new,**new5}).encode()
  # existing-train-references is loaded but unused by original structural inspector; retain original prior source.
  return self.z.read(n)
def delivery(kv):
 domain,m=kv
 try:
  mb,mi=select(m['manifestFile'],m['manifestSha256']);zb,zi=select(m['zipFile'],m['zipSha256'],m['zipBytes']);dm=strict(mb)
  require(dm['batch']=='BATCH-006' and dm['referenceHead']==HEAD and dm['inputPackageSha256']==ZIP_SHA and dm['assignmentPackageSha256']==ASSIGN and dm['domain']==domain and dm['cases']==200 and dm['pairedFamilies']==100,'DOMAIN_BINDING')
  pr=dm['priorBatchProvenance'];old=priorRoot['domains'][domain];old5=prior5Root['domains'][domain];require(pr['b004RootManifestSha256']==prior['root']['sha256'] and pr['b004DomainManifestSha256']==old['manifestSha256'] and pr['b005RootManifestSha256']==prior5['root']['sha256'] and pr['b005DomainManifestSha256']==old5['manifestSha256'] and pr['priorDedupCasesMerged']==2800,'PRIOR_DOMAIN_BIND')
  d=out/domain;d.mkdir(exist_ok=True);(d/'manifest.json').write_bytes(mb);(d/m['zipFile'].split('/')[-1]).write_bytes(zb)
  with zipfile.ZipFile(d/m['zipFile'].split('/')[-1]) as z:
   require(len(set(z.namelist()))==len(z.namelist()) and set(z.namelist())==set(dm['files'])|{'manifest.json'} and z.testzip() is None and z.read('manifest.json')==mb and sum(x.file_size for x in z.infolist())<=64*1024*1024,'ZIP')
   require({'decision-supervision.json','posterior-audit.json'}<=set(dm['files']),'SIDECAR_MISSING')
   for n,v in dm['files'].items():
    require(not n.startswith('/') and '\\' not in n and all(x not in ('','.','..') for x in n.split('/')),'PATH')
    b=z.read(n);require(sha(b)==v['sha256'] and len(b)==v['bytes'],'PAYLOAD:'+n)
    q=d/n;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(b)
  return {'domain':domain,'status':'EXACT_BYTES_MATCH','manifest':mi,'zip':zi,'cases':200}
 except Exception as e:return {'domain':domain,'status':'BLOCKED_BYTES','error':str(e)[:400]}
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool: rs=list(pool.map(delivery,r['domains'].items()))
base.BATCH='BATCH-006'
with zipfile.ZipFile(source) as z,zipfile.ZipFile(assignment) as a:
 for item in rs:
  if item['status']!='EXACT_BYTES_MATCH':continue
  d=item['domain'];root=out/d
  try:
   result=inspect_domain(Projection(z,a),d,root,expected_slots=100);item['structural']=result
  except Exception as e:item['structural']={'status':'BLOCKED','cases':0,'error':str(e)[:400]}
  try:
   rows=strict((root/'inputs.json').read_bytes());refs=strict((root/'references.json').read_bytes());labels=strict((root/'decision-supervision.json').read_bytes())
   require(isinstance(labels,list) and len(labels)==len(rows)==200,'SIDECAR_SHAPE')
   keys=set(labels[0]);idkey='id' if 'id' in keys else 'caseId' if 'caseId' in keys else 'case_id'
   require(set(x[idkey] for x in labels)=={x['id'] for x in rows} and len({x[idkey] for x in labels})==200,'SIDECAR_CASE_BINDING')
   post=strict((root/'posterior-audit.json').read_bytes());require(isinstance(post,list) and len(post)==200,'POSTERIOR_SHAPE')
   pk=next(k for k in ['id','caseId','case_id'] if k in post[0]);require({x[pk] for x in post}=={x['id'] for x in rows},'POSTERIOR_BIND')
   if d=='catalog':require(all(type(x['effects']) is int and x['effects']==0 for x in refs),'CATALOG_EFFECT_TYPE')
   else:require(all(x.get('expectedStatus')=='COMPLETE' or isinstance(x.get('expectedReason'),str) and x['expectedReason'] for x in refs),'MISSING_REASON')
   item['sidecar']={'status':'CASE_BINDING_PASS_NOT_SEMANTICALLY_REVIEWED','cases':200,'posteriorCases':500,'fields':sorted(keys),'sample':labels[0]}
  except Exception as e:item['sidecar']={'status':'BLOCKED','cases':0,'error':str(e)[:400]}
  print(d,item['structural']['status'],item['structural'].get('error',''),item['sidecar']['status'],item['sidecar'].get('error',''),flush=True)
result={'schema':'dh-r55-gemini-b006-intake/v1','status':'CANDIDATE_QUARANTINE_ONLY','root':ri,'summary':si,'domains':rs,'byteVerifiedCases':sum(x.get('cases',0) for x in rs),'structuralCases':sum(x.get('structural',{}).get('cases',0) for x in rs),'sidecarBoundCases':sum(x.get('sidecar',{}).get('cases',0) for x in rs),'authorReportedNearDuplicateFamilies':summary['qualityGates']['semanticNearDuplicateInternal'],'authorReportedSolverCalls':summary['actualTests']['workshopMilpRealSolver'],'nativeExecuted':0,'admitted':0,'dispatch':False,'heldout':'NOT_READ'}
(out/'intake-receipt.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='domains'}))
