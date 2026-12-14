import pathlib,sys,zipfile,hashlib,json
import gemini_intake as base
from gemini_intake import strict,sha,require,inspect_domain,HEAD,ZIP_SHA
fix,prior,archive,assignment,b1,assignment3,output=map(pathlib.Path,sys.argv[1:])
root=strict((fix/'manifest.json').read_bytes());summary=strict((fix/'summary.json').read_bytes());oldroot=strict((prior/'manifest.json').read_bytes());old=prior/'catalog';new=fix/'catalog'
rootsha=sha((prior/'manifest.json').read_bytes());om=strict((old/'manifest.json').read_bytes());mb=(new/'manifest.json').read_bytes();m=strict(mb);r=root['domains']['catalog']
a3=sha(assignment3.read_bytes());a2=sha(assignment.read_bytes())
require(a3=='e35cf9d1767cb3fcbf7b7e57d6326bcf8cf72d0405c92e1071e190d252b6df55' and a2=='248c68eae071c8f9e7cc617abc344546544f80c0cbc492c7c65da0af5a47bfee' and sha(archive.read_bytes())==ZIP_SHA,'ASSIGNMENTS')
for x in (root,summary,m):
 require(x['batch']=='BATCH-002-FIX' and x['referenceHead']==HEAD and x['inputPackageSha256']==ZIP_SHA and x['assignmentPackageSha256']==a3 and x['newCases']==0 and x['sourceB002RootManifestSHA256']==rootsha,'BINDING')
require(rootsha=='7f4d54b85387d321b71660f4919a59996365505ec9feece126cf8e3f3366f86c' and sha((fix/'summary.json').read_bytes())==root['summarySha256'],'ROOT')
require(sha(mb)==r['manifestSha256'] and sha((old/'manifest.json').read_bytes())==m['sourceB002DomainManifestSHA256']==oldroot['domains']['catalog']['manifestSha256'],'DOMAIN')
require(sha((old/'catalog.zip').read_bytes())==m['sourceB002ZipSHA256']==oldroot['domains']['catalog']['zipSha256'],'SOURCE_ZIP')
zb=(new/r['zipFile']).read_bytes();require(sha(zb)==r['zipSha256'] and len(zb)==r['zipBytes'],'ZIP')
require(set(m['files'])==set(om['files']),'FILE_SET');dest=output;dest.mkdir(exist_ok=True)
with zipfile.ZipFile(new/r['zipFile']) as z:
 require(len(set(z.namelist()))==len(z.namelist()) and set(z.namelist())==set(m['files'])|{'manifest.json'} and z.testzip() is None and z.read('manifest.json')==mb and sum(x.file_size for x in z.infolist())<=64*1024*1024,'ZIP_ENTRIES')
 for n,v in m['files'].items():
  require(not n.startswith('/') and '\\' not in n and all(x not in ('','.','..') for x in n.split('/')),'PATH')
  b=z.read(n);require(sha(b)==v['sha256'] and len(b)==v['bytes'],'HASH:'+n)
  o=(old/n).read_bytes();require(sha(o)==om['files'][n]['sha256'],'ORIGINAL:'+n)
  if n!='references.json':require(o==b,'UNEXPECTED_CHANGE:'+n)
  else:
   before,after=strict(o),strict(b);require(len(before)==len(after)==500,'REF_COUNT')
   for x,y in zip(before,after):
    require(x['referenceStatus']=='IMPLEMENTER_CANDIDATE_NOT_SEALED' and y['referenceStatus']=='CANDIDATE_SYNTHETIC_RULE_ORACLE_NOT_SEALED' and {**x,'referenceStatus':y['referenceStatus']}==y,'REFERENCE_DIFF')
  q=dest/n;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(b)
(dest/'manifest.json').write_bytes(mb)
class Projection:
 def __init__(self,z,a):self.z=z;self.a=a
 def namelist(self):return self.z.namelist()
 def read(self,n):
  if n.endswith('/family-plan-authoring.json'):return self.a.read(n)
  if n.endswith('/existing-train-inputs.json') or n.endswith('/existing-train-references.json'):
   name='inputs.json' if n.endswith('/existing-train-inputs.json') else 'references.json'
   return json.dumps(strict(self.z.read(n))+strict((b1/'catalog'/name).read_bytes()),ensure_ascii=False).encode()
  return self.z.read(n)
base.BATCH='BATCH-002-FIX'
with zipfile.ZipFile(archive) as z,zipfile.ZipFile(assignment) as a:
 projection=Projection(z,a);failure=None
 try:result=inspect_domain(projection,'catalog',dest)
 except ValueError as e:
  failure=str(e);require(failure=='CATALOG_AUTHORITY','UNEXPECTED_BLOCKER:'+failure)
  # Do not alter delivered reference or manifest bytes; diagnose the next contract checks using a separate temporary projection.
  import tempfile,shutil,subprocess
  refs=strict((dest/'references.json').read_bytes());inputs=strict((dest/'inputs.json').read_bytes())
  require(all(x.get('effects')=='NONE' and x['authority']=='NONE' for x in refs) and all(all(r['task'].get(k) is True for k in ['confirmed','current','readOnly']) for r in inputs),'AUTHORITY_DIFFERENCE')
  with tempfile.TemporaryDirectory(prefix='b002-fix-diagnostic-') as temp:
   d=pathlib.Path(temp)
   for n in m['files']:
    q=d/n;q.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(dest/n,q)
   raw=json.dumps([{**r,'effects':0} for r in refs],ensure_ascii=False).encode();(d/'references.json').write_bytes(raw)
   dm={**m,'files':{**m['files'],'references.json':{'sha256':sha(raw),'bytes':len(raw)}}};(d/'manifest.json').write_text(json.dumps(dm))
   try:result=inspect_domain(projection,'catalog',d);diagnostic={'status':'PASS_WITH_DIAGNOSTIC_EFFECTS_TYPE_PROJECTION','cases':result['cases'],'notAdmitted':True}
   except Exception as e:diagnostic={'status':'ADDITIONAL_BLOCKER','error':str(e)[:400],'notAdmitted':True}
  code="import fs from 'node:fs';import {bind} from '../r52-dm2-compact/compact.mjs';const x=JSON.parse(fs.readFileSync(0,'utf8'));const ref=new Map(x.refs.map(r=>[r.id,r]));let fail=[];for(const r of x.inputs)try{bind(r.task,ref.get(r.id).expectedProposal)}catch(e){fail.push({id:r.id,error:String(e.message)})}console.log(JSON.stringify({cases:x.inputs.length,failed:fail}));"
  proc=subprocess.run(['node','--input-type=module','-e',code],cwd=pathlib.Path(__file__).resolve().parent,input=json.dumps({'inputs':inputs,'refs':refs}),text=True,capture_output=True,timeout=30);require(proc.returncode==0,'BIND_PROBE');bindCheck=strict(proc.stdout)
  result={'status':'BLOCKED_INTAKE','cases':0,'error':failure,'effectsTypeMismatchCases':len(refs),'actualEffectsField':'NONE','requiredEffectsField':0,'diagnostic':diagnostic,'proposalBindCheck':bindCheck}
print(json.dumps({'schema':'dh-r55-gemini-b002-catalog-fix/v1','status':'EXACT_METADATA_CORRECTION_REMAINING_SCHEMA_BLOCKER' if failure else 'EXACT_METADATA_CORRECTION_STRUCTURAL_PASS_CANDIDATE_ONLY','rootSHA256':sha((fix/'manifest.json').read_bytes()),'sourceRootSHA256':rootsha,'manifestSHA256':sha(mb),'zipSHA256':sha(zb),'referenceStatusChanges':500,'otherFilesUnchanged':len(m['files'])-1,'authorOracleClaim':'NOT_INDEPENDENTLY_CERTIFIED','structural':result,'newCases':0,'nativeExecuted':0,'admitted':0,'semanticSealed':False,'heldout':'NOT_READ'},ensure_ascii=False,indent=2))
