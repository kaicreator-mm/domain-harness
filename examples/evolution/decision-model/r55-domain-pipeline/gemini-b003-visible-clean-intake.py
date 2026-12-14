import pathlib,sys,json,hashlib,zipfile,subprocess,concurrent.futures,collections
from gemini_intake import strict,sha,require,canonical,HEAD
p,src=map(pathlib.Path,sys.argv[1:3]);out=p/'verified';out.mkdir(exist_ok=True)
index=strict((p/'index.json').read_bytes())
def select(name,want=None,size=None):
 for x in sorted([x for x in index if x['Path']==name and (size is None or x['Size']==size)],key=lambda x:x['ModTime'],reverse=True):
  q=p/('id-'+x['ID'])
  if not q.exists():subprocess.run(['rclone','backend','copyid','bba_gdrive:',x['ID'],':local:'+str(q)],check=True,timeout=60,capture_output=True)
  b=q.read_bytes();require(len(b)==x['Size'] and hashlib.md5(b).hexdigest()==x['Hashes']['md5'],'DRIVE_BYTES')
  if want is None or sha(b)==want:return b,{'id':x['ID'],'path':name,'sha256':sha(b),'bytes':len(b)}
 raise ValueError('NO_EXACT_VERSION:'+name)
rb,ri=select('manifest.json');r=strict(rb);sb,si=select('summary.json',r['summary']['sha256'],r['summary']['bytes']);s=strict(sb)
orig=strict((src/'manifest.json').read_bytes());origsha=sha((src/'manifest.json').read_bytes());audit='3af8f26414ed2c410f8da807b0b66fbe4e0c118043e009dc38f1b97d21415d58'
require(origsha=='74641d99323e0a6b8e53e5e5b715eb2e8e0da17762a2e465f20edc62e324c26c','ORIGINAL_ROOT')
for v in [r,s]:
 require(v['batch']=='BATCH-003-VISIBLE-CLEAN' and v['referenceHead']==HEAD and v['sourceProvenance']['b003RootManifestSha256']==origsha and v['sourceProvenance']['contaminationAuditReportSha256']==audit and v['sourceProvenance']['originalB003Modified'] is False and v['totals']['reviewedCases']==6000 and v['totals']['newBusinessCases']==0 and v['qualificationStatus']=='NOT_QUALIFIED','ROOT_BIND')
require(r['totals']==s['totals'] and set(r['domains'])==set(orig['domains']),'DOMAIN_SET')
(out/'manifest.json').write_bytes(rb);(out/'summary.json').write_bytes(sb)
def inspect(kv):
 domain,v=kv
 mb,mi=select(v['manifestPath'],v['manifestSha256'],v['manifestBytes']);zb,zi=select(v['zipPath'],v['zipSha256'],v['zipBytes']);m=strict(mb);o=src/domain;om=strict((o/'manifest.json').read_bytes());prov=m['sourceProvenance']
 require(sha((o/'manifest.json').read_bytes())==orig['domains'][domain]['manifestSha256'] and prov['b003DomainManifestSha256']==orig['domains'][domain]['manifestSha256'],'SOURCE_DOMAIN')
 require(m['domain']==domain and m['batch']=='BATCH-003-VISIBLE-CLEAN' and m['referenceHead']==HEAD and m['qualificationStatus']=='NOT_QUALIFIED' and prov['b003RootManifestSha256']==origsha and prov['contaminationAuditReportSha256']==audit,'CLEAN_DOMAIN')
 for n,k in [('inputs.json','b003InputsSha256'),('decision-supervision.json','b003OriginalSidecarSha256'),('references.json',None)]:
  b=(o/n).read_bytes();require(sha(b)==om['files'][n]['sha256'] and len(b)==om['files'][n]['bytes'],'SOURCE_PAYLOAD')
  if k:require(sha(b)==prov[k],'SOURCE_BIND')
 rows={x['id']:x for x in strict((o/'inputs.json').read_bytes())};old={x['id']:x for x in strict((o/'decision-supervision.json').read_bytes())};refs={x['id']:x for x in strict((o/'references.json').read_bytes())}
 d=out/domain;d.mkdir(exist_ok=True);(d/'manifest.json').write_bytes(mb);(d/'delivery.zip').write_bytes(zb)
 with zipfile.ZipFile(d/'delivery.zip') as z:
  require(len(set(z.namelist()))==len(z.namelist()) and set(z.namelist())==set(m['files'])|{'manifest.json'} and set(m['files'])=={'decision-supervision-clean.json','posterior-audit-diff-ledger.json'} and z.testzip() is None and z.read('manifest.json')==mb and sum(x.file_size for x in z.infolist())<=32*1024*1024,'ZIP')
  for n,w in m['files'].items():
   b=z.read(n);require(sha(b)==w['sha256'] and len(b)==w['bytes'],'PAYLOAD');(d/n).write_bytes(b)
 labels=strict((d/'decision-supervision-clean.json').read_bytes());ledger=strict((d/'posterior-audit-diff-ledger.json').read_bytes());lm={x['id']:x for x in ledger}
 require(len(labels)==len(ledger)==len(rows)==len(old)==len(refs)==500 and {x['id'] for x in labels}==set(lm)==set(rows)==set(old)==set(refs),'ID_BIND')
 problems=[];conflicts=[];counts=collections.Counter()
 for x in labels:
  id=x['id'];row=rows[id];a=old[id];l=lm[id]
  for y in [x,l]:
   require(y['caseId']==id and y['family']==row['family'] and y['language']==row['language'] and y['stratum']==row['stratum'],'META')
   require(y['originalSidecarSha256']==prov['b003OriginalSidecarSha256'] and y['originalRowDigest']==sha(canonical(a).encode()) and y['visibleTaskDigest']==sha(canonical(row['task']).encode()),'ROW_DIGEST:'+id)
  require(x['reviewDisposition']==l['reviewDisposition'] and x['candidateLabelStatus']=='CANDIDATE_CLEAN_PROJECTION_NOT_SEALED' and l['auditStatus']=='POSTERIOR_DIFF_LEDGER_NOT_MODEL_INPUT','DISPOSITION')
  for k,value in l.get('removedPosteriorFields',{}).items():require(k in a and a[k]==value and k not in x,'REMOVED_FIELD:'+id+':'+k)
  for k,value in l.get('modifiedFields',{}).items():require(k in a and a[k]==value['originalValue'],'MODIFIED_FIELD:'+id+':'+k)
  counts[x['reviewDisposition']]+=1
  ev=x.get('visibleEvidenceBasis',{});snip=ev.get('questionSnippet')
  if not isinstance(snip,str) or not snip or snip not in row['task']['question']:problems.append({'id':id,'reason':'QUESTION_WITNESS_NOT_EXACT'})
  if domain=='catalog':
   proposed={k:x.get(k) for k in ('action','focus','requestIds')}
   if proposed!=refs[id]['expectedProposal']:conflicts.append({'id':id,'disposition':x['reviewDisposition'],'proposed':proposed,'originalReference':refs[id]['expectedProposal']})
 require(set(counts)<={'CLEAN_CANDIDATE','HOLD_FOR_REVIEW'} and counts['CLEAN_CANDIDATE']==m['counts']['cleanCandidates']==v['cleanCandidates'] and counts['HOLD_FOR_REVIEW']==m['counts']['heldForReview']==v['heldForReview'],'COUNTS')
 return {'domain':domain,'status':'EXACT_SOURCE_AND_PROJECTION_BYTES_BOUND_NOT_SEMANTICALLY_QUALIFIED','manifest':mi,'zip':zi,'cases':500,'authorClean':counts['CLEAN_CANDIDATE'],'authorHold':counts['HOLD_FOR_REVIEW'],'visibleSnippetRisks':problems,'catalogProposalConflicts':conflicts,'admitted':0}
def safe(kv):
 try:return inspect(kv)
 except Exception as e:return {'domain':kv[0],'status':'BLOCKED','error':str(e)[:400],'cases':0}
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:rs=list(pool.map(safe,r['domains'].items()))
for x in rs:print(x['domain'],x['status'],x.get('error',''),x.get('authorClean'),x.get('authorHold'),len(x.get('catalogProposalConflicts',[])),flush=True)
result={'schema':'dh-r55-b003-visible-clean-intake/v1','status':'CANDIDATE_CLEAN_PROJECTION_QUARANTINE','root':ri,'summary':si,'domains':rs,'sourceBoundCases':sum(x['cases'] for x in rs),'authorCleanBound':sum(x.get('authorClean',0) for x in rs),'authorHeldBound':sum(x.get('authorHold',0) for x in rs),'catalogProposalConflicts':sum(len(x.get('catalogProposalConflicts',[])) for x in rs),'visibleSnippetRisks':sum(len(x.get('visibleSnippetRisks',[])) for x in rs),'newBusinessCases':0,'admitted':0,'semanticCertified':False,'heldout':'NOT_READ'}
(out/'intake-receipt.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='domains'}))
