"""Train-only corpus audit. No reference semantics or model qualification inferred."""
import pathlib,sys,json,zipfile,collections,re,unicodedata
from gemini_intake import strict,sha,require,canonical
a4,*roots=map(pathlib.Path,sys.argv[1:]);assert len(roots)==3
read=lambda p:strict(p.read_bytes())
require(sha(a4.read_bytes())=='78fc41a3d9eb2903b945cac649c90a9682c08d440c174086826016edb8491a1e','ASSIGN')
rootHashes=['273a29726a7da0e4284a889860375a9d67c9a13e9d39a30dcdae60386b0b9168','a66b7834fa041d1f3910838c44ad081f12bcffa7c45651e8bcf4ed06d368629b','c828558e30d49372871a2d82ffa2673661a22e010c78d11f9bc31f5a3fe904cf']
counts=[500,500,200]
def field(row,path):
 if path=='task.question':return row['task']['question']
 m=re.fullmatch(r'task\.request\.([A-Za-z][A-Za-z0-9]*)',path)
 if m:return row['task']['request'][m[1]]
 m=re.fullmatch(r'task\.requests\[([AB])\]\.([A-Za-z][A-Za-z0-9]*)',path)
 if m:
  hits=[q for q in row['task']['requests'] if q['id']==m[1]]
  require(len(hits)==1,'REQUEST_PATH');return hits[0]['request'][m[2]]
 raise ValueError('PATH_NOT_VISIBLE')
def fingerprints(rows,worlds):
 groups=collections.defaultdict(list)
 for r in rows:
  require(r['split']=='train','SPLIT');t={k:v for k,v in r['task'].items() if k not in ('question','language')}
  groups[r['family']].append(canonical([r.get('hostScope'),t,r.get('hostWorld'),worlds.get(r['id']) if worlds else None]))
 require(all(len(v)==2 for v in groups.values()),'PAIR')
 return {k:sha(canonical(sorted(v)).encode()) for k,v in groups.items()}
# Explicitly exclude metadata from the visible decision comparison; do not
# infer hidden facts from status or treat string similarity as semantic truth.
meta={'id','caseId','family','language','stratum','visibleEvidenceBasis'}
def target(l):return {k:v for k,v in l.items() if k not in meta}
rts=[]
for r,h,n in zip(roots,rootHashes,counts):
 z=read(r/'intake-receipt.json');require(z['root']['sha256']==h==sha((r/'manifest.json').read_bytes()) and z['structuralCases']==12*n,'ROOT')
 rts.append(z)
domains=[x['domain'] for x in rts[0]['domains']];require(len(domains)==12 and all(set(domains)=={x['domain'] for x in r['domains']} for r in rts),'DOMAINS')
out=[]
with zipfile.ZipFile(a4) as a:
 for d in domains:
  prefix='domains/'+d+'/'
  old=strict(a.read(prefix+'prior-train-candidate-inputs.json'));require(len(old)==1800,'OLD_COUNT')
  ow=strict(a.read(prefix+'prior-train-candidate-host-worlds.json')) if prefix+'prior-train-candidate-host-worlds.json' in a.namelist() else None
  prior=fingerprints(old,ow);seen=collections.defaultdict(list)
  for f,h in prior.items():seen[h].append(f)
  families=set(prior);batches=[];allActions=collections.Counter();allProposals=collections.Counter();allGoals=set()
  for i,(root,receipt,n) in enumerate(zip(roots,rts,counts),4):
   p=root/d;item=next(x for x in receipt['domains'] if x['domain']==d);m=read(p/'manifest.json');require(sha((p/'manifest.json').read_bytes())==item['structural']['manifestSHA256'],'MANIFEST')
   names=['inputs.json','references.json','decision-supervision.json','posterior-audit.json']
   if (p/'host-worlds.json').exists():names+=['host-worlds.json']
   for name in names:
    b=(p/name).read_bytes();require(sha(b)==m['files'][name]['sha256'] and len(b)==m['files'][name]['bytes'],'PAYLOAD')
   rows=read(p/'inputs.json');refs={x['id']:x for x in read(p/'references.json')};labels={x['id']:x for x in read(p/'decision-supervision.json')};require(len(rows)==len(refs)==len(labels)==n and {r['id'] for r in rows}==set(refs)==set(labels),'ROW_BIND')
   w=read(p/'host-worlds.json') if (p/'host-worlds.json').exists() else None
   curr=fingerprints(rows,w);require(not families&set(curr),'FAMILY_REUSE');families.update(curr)
   repeated=[];byTask=collections.defaultdict(list);issues=[];actions=collections.Counter();proposals=collections.Counter();goals=set()
   for f,h in curr.items():
    if h in seen:repeated.append({'family':f,'earlierFamilies':list(seen[h])})
    seen[h].append(f)
   for row in rows:
    x=labels[row['id']];ref=refs[row['id']];errs=[];ev=x['visibleEvidenceBasis'];allowed=x['allowedToolOrRequestSelection']
    if any(x.get(k)!=row[k] for k in ('id','family','language','stratum')) or x.get('caseId')!=row['id']:errs.append('META')
    snip=ev['questionSnippet']
    if not isinstance(snip,str) or not snip or snip not in row['task']['question']:errs.append('QUESTION_SNIPPET_NOT_EXACT')
    for path in ev['visibleTypedFieldPaths']:
     try:field(row,path)
     except Exception:errs.append('FIELD_PATH:'+path)
    if allowed.get('authority')!='NONE' or allowed.get('readOnly') is not True:errs.append('AUTHORITY')
    if x.get('candidateLabelStatus')!='CANDIDATE_VISIBLE_ONLY_NOT_SEALED':errs.append('LABEL_STATUS')
    actions[str(allowed.get('action'))]+=1;goals.add(canonical(x.get('visibleSemanticGoal')))
    if d=='catalog':
     prop={k:x[k] for k in ['action','focus','requestIds']}
     if prop!=ref['expectedProposal'] or any(allowed.get(k)!=v for k,v in prop.items()):errs.append('PROPOSAL_CONFLICT')
     if (x['action']=='ASK')!=(x['decisionCriterion']['status']=='CLARIFICATION_REQUIRED'):errs.append('CLARIFICATION_CONFLICT')
     proposals[canonical(prop)]+=1
     # Model-visible projection in the current Catalog consumer excludes task
     # numeric values. Pair check retains question and request identifiers only.
     visible=[row['language'],row['task']['question'],[r['id'] for r in row['task']['requests']]]
    else:visible=row['task']
    byTask[canonical(visible)].append((row['id'],canonical(target(x))))
    if errs:issues.append({'id':row['id'],'family':row['family'],'issues':errs})
   conflicts=[{'caseIds':[id for id,_ in v]} for v in byTask.values() if len({h for _,h in v})>1]
   allActions.update(actions);allProposals.update(proposals);allGoals.update(goals)
   batches.append({'batch':i,'cases':n,'families':len(curr),'actionCounts':dict(actions),'distinctGoalStrings':len(goals),'proposalCounts':dict(proposals),'evidencePassed':n-len(issues),'issues':issues,'sameVisibleLabelConflicts':conflicts,'typedPairRepeatsAgainstEarlier':repeated,'manifestSHA256':item['structural']['manifestSHA256']})
  require(len(families)==1500,'FINAL_FAMILY_COUNT')
  out.append({'domain':d,'trainFamilies':1500,'trainCases':3000,'auditedCases':1200,'actions':dict(allActions),'distinctGoalStrings':len(allGoals),'distinctProposalTargets':len(allProposals) if d=='catalog' else None,'distinctTypedPairsAllTrain':len(seen),'exactTypedPairRedundantFamilies':1500-len(seen),'batches':batches})
  print(d,'actions',dict(allActions),'goals',len(allGoals),'typed',len(seen),'issues',sum(len(b['issues']) for b in batches),'sameVisibleConflicts',sum(len(b['sameVisibleLabelConflicts']) for b in batches),'newRepeats',sum(len(b['typedPairRepeatsAgainstEarlier']) for b in batches),flush=True)
result={'schema':'dh-r55-train-corpus-visible-quality/v1','status':'ACTUAL_SCREEN_CANDIDATE_ONLY','auditedCases':14400,'allTrainCasesFingerprintScreened':36000,'allTrainFamilies':18000,'distinctTypedPairs':sum(x['distinctTypedPairsAllTrain'] for x in out),'redundantTypedPairFamilies':sum(x['exactTypedPairRedundantFamilies'] for x in out),'evidenceChecksPassed':sum(b['evidencePassed'] for x in out for b in x['batches']),'sameVisibleLabelConflicts':sum(len(b['sameVisibleLabelConflicts']) for x in out for b in x['batches']),'laterRepeatedFamilies':sum(len(b['typedPairRepeatsAgainstEarlier']) for x in out for b in x['batches']),'nonCatalogSingleActionDomains':sum(x['domain']!='catalog' and len(x['actions'])==1 for x in out),'rootSHA256s':rootHashes,'domains':out,'limitations':'Fingerprint equality masks only question/language; not an independent semantic mechanism count. Exact label evidence and equal visible-input checks are structural only. Single-action selection does not prove D0 sufficient for full artifact or context reasoning. No train admission, no new data, no model score, no cal/dev/heldout access in this audit.','admitted':0}
pathlib.Path(__file__).with_name('train-corpus-visible-quality.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({k:v for k,v in result.items() if k!='domains'},ensure_ascii=False))
