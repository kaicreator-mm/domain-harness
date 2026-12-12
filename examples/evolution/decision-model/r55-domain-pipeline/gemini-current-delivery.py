import pathlib,sys,json,hashlib,zipfile,subprocess,concurrent.futures,collections
from gemini_intake import strict,sha,require,inspect_domain,HEAD,ZIP_SHA
import gemini_intake as base
p,source,assignment,old=map(pathlib.Path,sys.argv[1:5]);out=p/'verified';out.mkdir(exist_ok=True)
ASSIGN='248c68eae071c8f9e7cc617abc344546544f80c0cbc492c7c65da0af5a47bfee'
require(sha(source.read_bytes())==ZIP_SHA and sha(assignment.read_bytes())==ASSIGN,'SOURCE')
def select(index,name,want=None,size=None):
 matches=sorted([x for x in index if x['Path']==name and (size is None or x['Size']==size)],key=lambda x:x['ModTime'],reverse=True)
 for x in matches:
  q=p/('id-'+x['ID'])
  if not q.exists():subprocess.run(['rclone','backend','copyid','bba_gdrive:',x['ID'],':local:'+str(q)],check=True,timeout=45,capture_output=True)
  data=q.read_bytes()
  require(len(data)==x['Size'],'DRIVE_SIZE');require(hashlib.md5(data).hexdigest()==x['Hashes']['md5'],'DRIVE_MD5')
  if want is None or sha(data)==want:return data,{'path':name,'id':x['ID'],'sha256':sha(data),'bytes':len(data),'modified':x['ModTime']}
 raise ValueError('NO_EXACT_VERSION:'+name)
roots={};results={}
for batch in ['BATCH-001-FIX','BATCH-002']:
 index=strict((p/(batch+'-index.json')).read_bytes());rb,ri=select(index,'manifest.json');r=strict(rb)
 require(r['batch']==batch and r['referenceHead']==HEAD and r['inputPackageSha256']==ZIP_SHA and r['assignmentPackageSha256']==ASSIGN,'ROOT_BINDING')
 sb,si=select(index,'summary.json',r['summarySha256']);root=out/batch;root.mkdir(exist_ok=True);(root/'manifest.json').write_bytes(rb);(root/'summary.json').write_bytes(sb)
 roots[batch]={'manifest':ri,'summary':si,'declaredDomains':len(r['domains']),'duplicatePaths':sum(n>1 for n in collections.Counter(x['Path'] for x in index).values())}
 def domain_job(kv):
  domain,m=kv
  try:
   mb,mi=select(index,domain+'/manifest.json',m['manifestSha256']);zb,zi=select(index,domain+'/'+m['zipFile'],m['zipSha256'],m['zipBytes']);d=root/domain;d.mkdir(exist_ok=True)
   (d/'manifest.json').write_bytes(mb);(d/m['zipFile']).write_bytes(zb);dm=strict(mb)
   require(dm['inputPackageSha256']==ZIP_SHA and dm['batch']==batch and dm['referenceHead']==HEAD,'DOMAIN_BINDING')
   require(dm.get('assignmentPackageSha256',ASSIGN)==ASSIGN,'ASSIGNMENT_BINDING')
   with zipfile.ZipFile(d/m['zipFile']) as z:
    require(len(set(z.namelist()))==len(z.namelist()) and set(z.namelist())==set(dm['files'])|{'manifest.json'},'ZIP_ENTRIES')
    require(sum(x.file_size for x in z.infolist())<=64*1024*1024 and z.testzip() is None and z.read('manifest.json')==mb,'ZIP')
    for n,v in dm['files'].items():
     require(not n.startswith('/') and '\\' not in n and all(x not in ('','.','..') for x in n.split('/')),'PATH')
     b=z.read(n);require(sha(b)==v['sha256'] and len(b)==v['bytes'],'PAYLOAD_HASH:'+n)
     if batch=='BATCH-002':
      q=d/n;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(b)
   return {'domain':domain,'status':'EXACT_ZIP_AND_MANIFEST_MATCH','manifest':mi,'zip':zi,'cases':dm['cases'],'fileCount':len(dm['files'])}
  except Exception as e:return {'domain':domain,'status':'BLOCKED','error':str(e)[:300]}
 with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool: rs=list(pool.map(domain_job,r['domains'].items()))
 results[batch]=rs;print(batch,[(x['domain'],x['status']) for x in rs],flush=True)
 if batch=='BATCH-001-FIX':
  require(all(x['status']=='EXACT_ZIP_AND_MANIFEST_MATCH' for x in rs),'FIX_INTEGRITY')
  dest=out/'fixed-original';dest.mkdir(exist_ok=True)
  cmd=[sys.executable,str(pathlib.Path(__file__).parent/'gemini_fix_intake.py'),str(root),str(old),str(dest),str(source),str(assignment)]
  z=subprocess.run(cmd,check=True,capture_output=True,text=True,timeout=60);fixed=strict(z.stdout);require(fixed['status']=='FIX_CANDIDATE_ONLY' and not fixed['bindingIssues'],'FIX_STILL_BLOCKED');(out/'fix-intake.json').write_text(z.stdout)
# independently bound B002 assignment, B001 disjoint IDs. Reuse unchanged structural validator through read-only source projection.
class Projection:
 def __init__(self,z,a):self.z=z;self.a=a
 def namelist(self):return self.z.namelist()
 def read(self,n):
  if n.endswith('/family-plan-authoring.json'):return self.a.read(n)
  if n.endswith('/existing-train-inputs.json') or n.endswith('/existing-train-references.json'):
   domain=n.split('/')[1];name='inputs.json' if n.endswith('/existing-train-inputs.json') else 'references.json'
   return canonical_bytes(strict(self.z.read(n))+strict((old/domain/name).read_bytes()))
  if n.endswith('/existing-train-host-worlds.json'):
   domain=n.split('/')[1];return canonical_bytes({**strict(self.z.read(n)),**strict((old/domain/'host-worlds.json').read_bytes())})
  return self.z.read(n)
def canonical_bytes(x):return json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()
base.BATCH='BATCH-002'
with zipfile.ZipFile(source) as z,zipfile.ZipFile(assignment) as a:
 for item in results['BATCH-002']:
  if item['status']!='EXACT_ZIP_AND_MANIFEST_MATCH':continue
  d=item['domain']
  try:
   dm=strict((out/'BATCH-002'/d/'manifest.json').read_bytes());require(dm['assignmentPackageSha256']==ASSIGN,'DOMAIN_ASSIGNMENT')
   result=inspect_domain(Projection(z,a),d,out/'BATCH-002'/d)
   require(result['cases']==500,'FULL_DELIVERY');item['structural']=result
  except Exception as e:item['structural']={'status':'BLOCKED_INTAKE','error':str(e)[:400]}
summary={'schema':'dh-r55-gemini-current-delivery/v1','roots':roots,'results':results,'fixedStatus':fixed['status'],'fixedLabels':fixed['reasonLabels'],'newCasesByteVerified':sum(x.get('cases',0) for x in results['BATCH-002'] if x['status']=='EXACT_ZIP_AND_MANIFEST_MATCH'),'newCasesStructurallyInspected':sum(x.get('structural',{}).get('cases',0) for x in results['BATCH-002']),'nativeExecuted':0,'admitted':0,'heldout':'NOT_READ'}
(out/'current-receipt.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:v for k,v in summary.items() if k!='results'}));print([(x['domain'],x.get('structural',{}).get('status'),x.get('structural',{}).get('error')) for x in results['BATCH-002']])
