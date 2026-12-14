import pathlib,sys,json,hashlib,zipfile,subprocess,concurrent.futures,collections
import gemini_intake as base
from gemini_intake import strict,sha,require,inspect_domain,HEAD,ZIP_SHA
p,source,assignment,a4,b4=map(pathlib.Path,sys.argv[1:6]);out=p/'verified';out.mkdir(exist_ok=True)
ASSIGN='82dcc38307653b296e9dd4e4de5599377b9f2dd656f3b95f7f7bf2f4493ab473'
require(sha(source.read_bytes())==ZIP_SHA and sha(assignment.read_bytes())==ASSIGN,'SOURCE')
require(sha(a4.read_bytes())=='78fc41a3d9eb2903b945cac649c90a9682c08d440c174086826016edb8491a1e','PRIOR_ASSIGNMENT')
prior=strict((b4/'intake-receipt.json').read_bytes());priorRoot=strict((b4/'manifest.json').read_bytes())
require(prior['byteVerifiedCases']==prior['structuralCases']==6000 and prior['root']['sha256']==sha((b4/'manifest.json').read_bytes()),'B004_VERIFIED')
priorZip=zipfile.ZipFile(a4)
index=strict((p/'index.json').read_bytes())
def select(name,want=None,size=None):
 for x in sorted([x for x in index if x['Path']==name and (size is None or x['Size']==size)],key=lambda x:x['ModTime'],reverse=True):
  q=p/('id-'+x['ID'])
  if not q.exists():subprocess.run(['rclone','backend','copyid','bba_gdrive:',x['ID'],':local:'+str(q)],check=True,timeout=60,capture_output=True)
  b=q.read_bytes();require(len(b)==x['Size'] and hashlib.md5(b).hexdigest()==x['Hashes']['md5'],'DRIVE_BYTES')
  if want is None or sha(b)==want:return b,{'id':x['ID'],'path':name,'sha256':sha(b),'bytes':len(b)}
 raise ValueError('NO_EXACT_VERSION:'+name)
rb,ri=select('manifest.json');r=strict(rb);require(r['referenceHead']==HEAD and r['batch']=='BATCH-005' and r['inputPackageSha256']==ZIP_SHA and r['assignmentPackageSha256']==ASSIGN and r['totals']['cases']==6000,'ROOT')
require(r['b004Provenance']['b004RootManifestSha256']==prior['root']['sha256'] and r['totals']['priorDedupCases']==27600,'PRIOR_ROOT_BIND');sb,si=select('summary.json',r['summary']['sha256'],r['summary']['bytes']);summary=strict(sb);require(summary['batch']=='BATCH-005' and summary['totals']['cases']==6000,'SUMMARY')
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
   rows=old+strict(raw);require(len(rows)==2300 and all(x['split']=='train' for x in rows) and len({x['id'] for x in rows})==2300,'PRIOR_ROWS');return json.dumps(rows).encode()
  if n.endswith('/existing-train-host-worlds.json'):
   dom=n.split('/')[1];old=strict(priorZip.read(n.replace('existing-train-host-worlds.json','prior-train-candidate-host-worlds.json')));raw=(b4/dom/'host-worlds.json').read_bytes();dm=strict((b4/dom/'manifest.json').read_bytes());require(sha(raw)==dm['files']['host-worlds.json']['sha256'],'PRIOR_WORLDS');new=strict(raw);require(not set(old)&set(new),'PRIOR_WORLD_OVERLAP');return json.dumps({**old,**new}).encode()
  # existing-train-references is loaded but unused by original structural inspector; retain original prior source.
  return self.z.read(n)
def delivery(kv):
 domain,m=kv
 try:
  mb,mi=select(domain+'/manifest.json',m['manifestSha256'],m['manifestBytes']);zb,zi=select(domain+'/'+m['zipPath'].split('/')[-1],m['zipSha256'],m['zipBytes']);dm=strict(mb)
  require(dm['batch']=='BATCH-005' and dm['referenceHead']==HEAD and dm['inputPackageSha256']==ZIP_SHA and dm['assignmentPackageSha256']==ASSIGN and dm['domain']==domain and dm['cases']==500,'DOMAIN_BINDING')
  pr=dm['b004Provenance'];old=priorRoot['domains'][domain];require(pr['b004RootManifestSha256']==prior['root']['sha256'] and pr['b004DomainManifestSha256']==old['manifestSha256'] and pr['b004DomainZipSha256']==old['zipSha256'] and pr['priorDedupCasesMerged']==2300 and m['b004DomainManifestSha256']==old['manifestSha256'],'PRIOR_DOMAIN_BIND')
  d=out/domain;d.mkdir(exist_ok=True);(d/'manifest.json').write_bytes(mb);(d/m['zipPath'].split('/')[-1]).write_bytes(zb)
  with zipfile.ZipFile(d/m['zipPath'].split('/')[-1]) as z:
   require(len(set(z.namelist()))==len(z.namelist()) and set(z.namelist())==set(dm['files'])|{'manifest.json'} and z.testzip() is None and z.read('manifest.json')==mb and sum(x.file_size for x in z.infolist())<=64*1024*1024,'ZIP')
   require({'decision-supervision.json','posterior-audit.json'}<=set(dm['files']),'SIDECAR_MISSING')
   for n,v in dm['files'].items():
    require(not n.startswith('/') and '\\' not in n and all(x not in ('','.','..') for x in n.split('/')),'PATH')
    b=z.read(n);require(sha(b)==v['sha256'] and len(b)==v['bytes'],'PAYLOAD:'+n)
    q=d/n;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(b)
  return {'domain':domain,'status':'EXACT_BYTES_MATCH','manifest':mi,'zip':zi,'cases':500}
 except Exception as e:return {'domain':domain,'status':'BLOCKED_BYTES','error':str(e)[:400]}
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool: rs=list(pool.map(delivery,r['domains'].items()))
base.BATCH='BATCH-005'
with zipfile.ZipFile(source) as z,zipfile.ZipFile(assignment) as a:
 for item in rs:
  if item['status']!='EXACT_BYTES_MATCH':continue
  d=item['domain'];root=out/d
  try:
   result=inspect_domain(Projection(z,a),d,root);item['structural']=result
  except Exception as e:item['structural']={'status':'BLOCKED','cases':0,'error':str(e)[:400]}
  try:
   rows=strict((root/'inputs.json').read_bytes());refs=strict((root/'references.json').read_bytes());labels=strict((root/'decision-supervision.json').read_bytes())
   require(isinstance(labels,list) and len(labels)==len(rows)==500,'SIDECAR_SHAPE')
   keys=set(labels[0]);idkey='id' if 'id' in keys else 'caseId' if 'caseId' in keys else 'case_id'
   require(set(x[idkey] for x in labels)=={x['id'] for x in rows} and len({x[idkey] for x in labels})==500,'SIDECAR_CASE_BINDING')
   post=strict((root/'posterior-audit.json').read_bytes());require(isinstance(post,list) and len(post)==500,'POSTERIOR_SHAPE')
   pk=next(k for k in ['id','caseId','case_id'] if k in post[0]);require({x[pk] for x in post}=={x['id'] for x in rows},'POSTERIOR_BIND')
   if d=='catalog':require(all(type(x['effects']) is int and x['effects']==0 for x in refs),'CATALOG_EFFECT_TYPE')
   else:require(all(x.get('expectedStatus')=='COMPLETE' or isinstance(x.get('expectedReason'),str) and x['expectedReason'] for x in refs),'MISSING_REASON')
   item['sidecar']={'status':'CASE_BINDING_PASS_NOT_SEMANTICALLY_REVIEWED','cases':500,'posteriorCases':500,'fields':sorted(keys),'sample':labels[0]}
  except Exception as e:item['sidecar']={'status':'BLOCKED','cases':0,'error':str(e)[:400]}
  print(d,item['structural']['status'],item['structural'].get('error',''),item['sidecar']['status'],item['sidecar'].get('error',''),flush=True)
result={'schema':'dh-r55-gemini-b005-intake/v1','status':'CANDIDATE_QUARANTINE_ONLY','root':ri,'summary':si,'domains':rs,'byteVerifiedCases':sum(x.get('cases',0) for x in rs),'structuralCases':sum(x.get('structural',{}).get('cases',0) for x in rs),'sidecarBoundCases':sum(x.get('sidecar',{}).get('cases',0) for x in rs),'authorReportedNearDuplicateFamilies':summary['totals']['nearDuplicateFamiliesInternal'],'authorReportedSolverCalls':summary['totals']['realMilpSolverCalls'],'nativeExecuted':0,'admitted':0,'dispatch':False,'heldout':'NOT_READ'}
(out/'intake-receipt.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='domains'}))
