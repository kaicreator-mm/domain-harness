import pathlib,sys,zipfile,json,hashlib
import gemini_intake as base
from gemini_intake import strict,sha,require,inspect_domain,HEAD,ZIP_SHA
d,b2,b3,src,a2,a3,a4,b1=map(pathlib.Path,sys.argv[1:])
require(sha(src.read_bytes())==ZIP_SHA,'SOURCE')
require(sha(a4.read_bytes())=='78fc41a3d9eb2903b945cac649c90a9682c08d440c174086826016edb8491a1e','A4')
require(sha(a2.read_bytes())=='248c68eae071c8f9e7cc617abc344546544f80c0cbc492c7c65da0af5a47bfee','A2')
require(sha(a3.read_bytes())=='e35cf9d1767cb3fcbf7b7e57d6326bcf8cf72d0405c92e1071e190d252b6df55','A3')
def read(p):return strict(p.read_bytes())
class Projection:
 def __init__(self,z,a,mode):self.z=z;self.a=a;self.mode=mode
 def namelist(self):return self.z.namelist()
 def read(self,n):
  if n.endswith('/family-plan-authoring.json'):return self.a.read(n)
  if n.endswith('/existing-train-inputs.json'):
   if self.mode==3:return self.a.read(n.replace('existing-train-inputs.json','prior-train-candidate-inputs.json'))
   return json.dumps(strict(self.z.read(n))+read(b1/'catalog'/'inputs.json')).encode()
  return self.z.read(n)
def files(m):
 f=m['files']
 if isinstance(f,list):
  require(all(isinstance(x,dict) and 'path' in x for x in f),'FILE_LIST')
  require(len({x['path'] for x in f})==len(f),'DUP_PATH')
  f={x['path']:{'sha256':x['sha256'],'bytes':x['bytes']} for x in f}
 require(isinstance(f,dict) and all(type(v['bytes']) is int and isinstance(v['sha256'],str) for v in f.values()),'FILE_MAP')
 return f
results=[]
for batch,old,assignment,mode in [('BATCH-002-FIX-R2',b2,a2,2),('BATCH-003-FIX',b3,a3,3)]:
 root=d/batch/'received';r=read(root/'manifest.json');m=read(root/'catalog/manifest.json');prov=r['sourceProvenance'];entry=r['domains']['catalog'];orig=read(old/'catalog/manifest.json');oldr=read(old/'manifest.json')
 for x in [r,m]:
  require(x['batch']==batch and x['referenceHead']==HEAD and x['inputPackageSha256']==ZIP_SHA and x['assignmentPackageSha256']==sha(a4.read_bytes()) and x['newCases']==0 and x['rectifiedCases']==500,'BIND')
  require(x['sourceProvenance']==prov,'PROVENANCE')
 require(prov['sourceRootManifestSHA256']==sha((old/'manifest.json').read_bytes()) and prov['sourceDomainManifestSHA256']==sha((old/'catalog/manifest.json').read_bytes()) and prov['sourceZipSHA256']==sha((old/'catalog/catalog.zip').read_bytes()),'OLD_BIND')
 require(sha((root/'summary.json').read_bytes())==r['summary']['sha256'] and (root/'summary.json').stat().st_size==r['summary']['bytes'],'SUMMARY')
 mb=(root/'catalog/manifest.json').read_bytes();zb=(root/'catalog/catalog.zip').read_bytes();require(sha(mb)==entry['manifestSha256'] and len(mb)==entry['manifestBytes'] and sha(zb)==entry['zipSha256'] and len(zb)==entry['zipBytes'],'NEW_BIND')
 mf,of=files(m),files(orig);require(set(mf)==set(of),'FILE_SET')
 out=d/batch/'verified';out.mkdir(exist_ok=True)
 with zipfile.ZipFile(root/'catalog/catalog.zip') as z,zipfile.ZipFile(old/'catalog/catalog.zip') as oz:
  require(set(z.namelist())==set(mf)|{'manifest.json'} and len(set(z.namelist()))==len(z.namelist()) and z.testzip() is None and z.read('manifest.json')==mb and sum(x.file_size for x in z.infolist())<=64*1024*1024,'ZIP')
  for n,v in mf.items():
   require(not n.startswith('/') and chr(92) not in n and all(x not in ('','.','..') for x in n.split('/')),'PATH')
   b=z.read(n);o=oz.read(n);require(sha(b)==v['sha256'] and len(b)==v['bytes'] and sha(o)==of[n]['sha256'],'PAYLOAD')
   if n=='references.json':
    before,after=strict(o),strict(b);require(len(before)==len(after)==500,'COUNT')
    require(sha(o)==prov['sourceReferencesSHA256'],'REF_SOURCE')
    for x,y in zip(before,after):
     require(x['effects']=='NONE' and type(y['effects']) is int and y['effects']==0 and {**x,'effects':0}==y,'DIFF')
   else:require(b==o,'OTHER_CHANGE:'+n)
   q=out/n;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(b)
 (out/'manifest.json').write_bytes(mb)
 base.BATCH=batch
 with zipfile.ZipFile(src) as z,zipfile.ZipFile(assignment) as a:
  s=inspect_domain(Projection(z,a,mode),'catalog',out)
 require(s['cases']==500,'STRUCTURE')
 results.append({'batch':batch,'rootSHA256':sha((root/'manifest.json').read_bytes()),'manifestSHA256':sha(mb),'zipSHA256':sha(zb),'effectsCorrections':500,'unchangedFiles':len(mf)-1,'structural':s,'newCases':0})
 print(batch,'500 exact corrections and structural pass',flush=True)
# Separate author report: bind source and IDs, verify ZIP recovers exact original markdown if present.
root=d/'BATCH-003-FIX'/'received';r=read(root/'manifest.json');audit=read(root/'b003-visible-field-contamination-audit.json')
report=next(x for x in r['extraReports'] if x['path'].endswith('.json'))
require(sha((root/report['path']).read_bytes())==report['sha256'] and (root/report['path']).stat().st_size==report['bytes'],'AUDIT_HASH')
require(audit['sourceRootManifestSHA256']==sha((b3/'manifest.json').read_bytes()) and audit['originalSidecarsModified'] is False,'AUDIT_BIND')
for dom,x in audit['summaryByDomain'].items():require(sha((b3/dom/'decision-supervision.json').read_bytes())==x['sourceFileSHA256'],'SIDECAR_BIND')
records=audit['contaminatedCaseRecords'];print('audit record shape',type(records).__name__,str(records[0] if isinstance(records,list) else next(iter(records.items())))[:350])
markdown=next(x for x in r['extraReports'] if x['path'].endswith('.md'))
with zipfile.ZipFile(root/'b003-visible-field-contamination-audit.zip') as z:
 names=z.namelist();matches=[n for n in names if n.endswith('/'+markdown['path']) or n==markdown['path']];mdok=len(matches)==1 and sha(z.read(matches[0]))==markdown['sha256'] and len(z.read(matches[0]))==markdown['bytes']
result={'schema':'dh-r55-gemini-effects-fix-intake/v1','status':'EXACT_1000_METADATA_CORRECTIONS_STRUCTURAL_PASS_CANDIDATE_ONLY','results':results,'effectsCorrections':1000,'structuralCases':1000,'authorAudit':{'sourceBound':True,'sha256':report['sha256'],'authorReportedAudited':audit['totalAuditedCases'],'authorReportedContaminated':audit['totalContaminatedCases'],'markdownExactRecovered':mdok,'semanticCertified':False},'newCases':0,'nativeExecuted':0,'admitted':0,'heldout':'NOT_READ'}
(d/'effects-fix-receipt.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='results'}))
