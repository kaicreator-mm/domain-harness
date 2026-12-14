import pathlib,sys,json,hashlib,zipfile,collections
from gemini_intake import strict,sha,require,inspect_domain,HEAD,ZIP_SHA
root,old,output,archive,assignment=map(pathlib.Path,sys.argv[1:6])
require(sha(assignment.read_bytes())=='248c68eae071c8f9e7cc617abc344546544f80c0cbc492c7c65da0af5a47bfee','ASSIGNMENT_HASH')
with zipfile.ZipFile(assignment) as z: target=strict(z.read('fix-case-ids.json'))['caseIds']
rb=(root/'manifest.json').read_bytes();r=strict(rb)
require(r['referenceHead']==HEAD and r['batch']=='BATCH-001-FIX' and r['newCases']==0,'ROOT_BINDING')
# Inspect content against independently pinned original bytes, even when author metadata is wrong.
# Never accept the corrected delivery until its explicit package binding is exact.
bindingIssues=[]
if r.get('inputPackageSha256')!=ZIP_SHA:bindingIssues.append({'path':'manifest.json','field':'inputPackageSha256','actual':r.get('inputPackageSha256'),'expected':ZIP_SHA})
require(sha((root/'summary.json').read_bytes())==r['summarySha256'],'SUMMARY_HASH')
summary=strict((root/'summary.json').read_bytes())
if summary.get('inputPackageSha256')!=ZIP_SHA:bindingIssues.append({'path':'summary.json','field':'inputPackageSha256','actual':summary.get('inputPackageSha256'),'expected':ZIP_SHA})
require(r['assignmentPackageSha256']==sha(assignment.read_bytes()),'ASSIGNMENT_BINDING')
require(set(r['domains'])=={'catalog','repair-quote','commercial-order','inventory-fulfillment'},'FIX_DOMAINS')
require(sha(archive.read_bytes())==ZIP_SHA,'SOURCE_ARCHIVE_HASH')
require(sha((old/'manifest.json').read_bytes())=='5b8be082ebbbc6acde41443c4bf978585c54784c76b5c1624dfd07580f0b9e5f','ORIGINAL_ROOT')
origRoot=strict((old/'manifest.json').read_bytes())
out=[]
for domain,item in r['domains'].items():
 d=root/domain;od=old/domain;dest=output/domain;dest.mkdir(parents=True,exist_ok=True)
 ob=(od/'manifest.json').read_bytes();nb=(d/'manifest.json').read_bytes();om=strict(ob);nm=strict(nb)
 require(sha(ob)==item['originalManifestSHA256']==nm['originalManifestSHA256'],'ORIGINAL_MANIFEST')
 require(sha(nb)==item['manifestSha256'],'REVISED_MANIFEST')
 require(nm['referenceHead']==HEAD and nm['scopeId']==om['scopeId'] and nm['domain']==domain and nm['batch']=='BATCH-001-FIX' and nm['cases']==om['cases']==500,'DOMAIN_BINDING')
 if nm.get('inputPackageSha256')!=ZIP_SHA:bindingIssues.append({'path':domain+'/manifest.json','field':'inputPackageSha256','actual':nm.get('inputPackageSha256'),'expected':ZIP_SHA})
 require(set(nm['files'])==set(om['files']),'FILE_SET')
 zb=(d/item['zipFile']).read_bytes();require(sha(zb)==item['zipSha256'] and len(zb)==item['zipBytes'],'ZIP_BINDING')
 changes=[];newReasons={}
 with zipfile.ZipFile(d/item['zipFile']) as z:
  require(len(set(z.namelist()))==len(z.namelist()) and set(z.namelist())==set(nm['files'])|{'manifest.json'},'ZIP_ENTRIES')
  require(sum(x.file_size for x in z.infolist())<=64*1024*1024,'ZIP_CAP')
  require(z.testzip() is None and z.read('manifest.json')==nb,'ZIP_MANIFEST')
  for name,meta in nm['files'].items():
   require(not name.startswith('/') and all(x not in ('','.','..') for x in name.split('/')) and '\\' not in name,'ZIP_PATH')
   data=z.read(name);require(sha(data)==meta['sha256'] and len(data)==meta['bytes'],'FILE_HASH:'+name)
   require(origRoot['files'][domain+'/'+name]==om['files'][name],'ROOT_ORIGINAL_BINDING')
   if meta!=om['files'][name]:changes.append(name)
   if name!='references.json' or domain not in target:
    require(meta==om['files'][name],'UNEXPECTED_CHANGE:'+name)
    if (od/name).is_file():require((od/name).read_bytes()==data,'ORIGINAL_BYTES:'+name)
    else:require(domain in ['catalog','repair-quote'] and name=='generation-method.md','MISSING_ORIGINAL')
   q=dest/name;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(data)
  require(changes==(['references.json'] if domain in target else []),'CHANGED_FILES')
  if domain in target:
   a=strict((od/'references.json').read_bytes());b=strict(z.read('references.json'));require(len(a)==len(b)==500,'REF_COUNT')
   require([x['id'] for x in a]==[x['id'] for x in b],'REF_ORDER')
   for x,y in zip(a,b):
    if x==y:continue
    require(x['id'] in target[domain] and x['expectedStatus']!='COMPLETE' and 'expectedReason' not in x,'UNEXPECTED_LABEL_CHANGE')
    v=dict(y);reason=v.pop('expectedReason',None);require(v==x and isinstance(reason,str) and reason,'REFERENCE_DIFF')
    newReasons[x['id']]=reason
   require(set(newReasons)==set(target[domain]),'REASON_ID_SET')
  # Keep original manifest for exactly recovered Catalog/Repair, not for revised reference files.
  (dest/'manifest.json').write_bytes(ob if domain not in target else nb)
  structural=None
  if domain not in target:
   with zipfile.ZipFile(archive) as source:structural=inspect_domain(source,domain,dest)
  out.append({'domain':domain,'status':'FIX_BYTES_VERIFIED_NOT_SEALED','originalManifestSHA256':sha(ob),'revisedManifestSHA256':sha(nb),'zipSHA256':sha(zb),'changedFiles':changes,'exactMarkdownRecovered':domain not in target,'reasonLabels':len(newReasons),'reasonIds':newReasons,'structural':structural})
report={'schema':'dh-r55-gemini-b001-fix-intake/v1','status':'BLOCKED_FIX_SOURCE_BINDING_CONTENT_INSPECTED' if bindingIssues else 'FIX_CANDIDATE_ONLY','bindingIssues':bindingIssues,'rootManifestSHA256':sha(rb),'summarySHA256':r['summarySha256'],'domains':out,'recoveredMarkdown':sum(x['exactMarkdownRecovered'] for x in out),'reasonLabels':sum(x['reasonLabels'] for x in out),'newCases':0,'admitted':0,'dispatch':False,'heldout':'NOT_READ'}
print(json.dumps(report,ensure_ascii=False,indent=2))
