"""Candidate-only visible label and typed-pair risk screen. No semantic seal."""
import json,sys,pathlib,zipfile,re,collections
from gemini_intake import strict,sha,require,canonical
root,assignment=map(pathlib.Path,sys.argv[1:3])
def read(p):return strict(p.read_bytes())
receipt=read(root/'intake-receipt.json')
require(receipt['root']['sha256']==sha((root/'manifest.json').read_bytes()),'ROOT')
require(receipt['structuralCases']==6000,'INTAKE')
require(sha(assignment.read_bytes())=='78fc41a3d9eb2903b945cac649c90a9682c08d440c174086826016edb8491a1e','ASSIGNMENT')
def field(row,path):
 # The visible task is the only permitted evidence object. ID-selector
 # paths refer to exactly one request's typed payload.
 if path=='task.question':return row['task']['question']
 m=re.fullmatch(r'task\.request\.([A-Za-z][A-Za-z0-9]*)',path)
 if m:return row['task']['request'][m[1]]
 m=re.fullmatch(r'task\.requests\[([AB])\]\.([A-Za-z][A-Za-z0-9]*)',path)
 if m:
  hits=[q for q in row['task']['requests'] if q['id']==m[1]]
  require(len(hits)==1,'REQUEST_PATH');return hits[0]['request'][m[2]]
 raise ValueError('PATH_NOT_VISIBLE')
def typed(r,w):
 task={k:v for k,v in r['task'].items() if k not in ('question','language')}
 return [r.get('hostScope'),task,r.get('hostWorld'),w.get(r['id']) if w else None]
def groups(rows,w):
 f=collections.defaultdict(list)
 for r in rows:f[r['family']].append(typed(r,w))
 require(all(len(v)==2 for v in f.values()),'PAIR_SIZE')
 return {k:sha(canonical(sorted(canonical(x) for x in v)).encode()) for k,v in f.items()}
results=[]
with zipfile.ZipFile(assignment) as a:
 for item in receipt['domains']:
  domain=item['domain'];p=root/domain;m=read(p/'manifest.json')
  require(sha((p/'manifest.json').read_bytes())==item['structural']['manifestSHA256'],'MANIFEST')
  names=['inputs.json','references.json','decision-supervision.json','posterior-audit.json']
  if (p/'host-worlds.json').exists():names+=['host-worlds.json']
  for n in names:
   b=(p/n).read_bytes();require(sha(b)==m['files'][n]['sha256'] and len(b)==m['files'][n]['bytes'],'PAYLOAD')
  rows=read(p/'inputs.json');refs={x['id']:x for x in read(p/'references.json')};labels={x['id']:x for x in read(p/'decision-supervision.json')}
  w=read(p/'host-worlds.json') if (p/'host-worlds.json').exists() else None
  prefix='domains/'+domain+'/'
  old=strict(a.read(prefix+'prior-train-candidate-inputs.json'))
  ow=strict(a.read(prefix+'prior-train-candidate-host-worlds.json')) if prefix+'prior-train-candidate-host-worlds.json' in a.namelist() else None
  prev=collections.defaultdict(list);curr=collections.defaultdict(list)
  for k,h in groups(old,ow).items():prev[h].append(k)
  for k,h in groups(rows,w).items():curr[h].append(k)
  repeats=[{'fingerprint':h,'families':v,'priorFamilies':prev.get(h,[])} for h,v in curr.items() if len(v)>1 or h in prev]
  bad=[];bytask=collections.defaultdict(list);sem=collections.Counter()
  for r in rows:
   x=labels[r['id']];ref=refs[r['id']];errs=[]
   if any(x.get(k)!=r[k] for k in ('id','family','language','stratum')) or x.get('caseId')!=r['id']:errs.append('METADATA')
   ev=x['visibleEvidenceBasis'];snip=ev['questionSnippet']
   if not isinstance(snip,str) or not snip or snip not in r['task']['question']:errs.append('QUESTION_SNIPPET_NOT_EXACT')
   for path in ev['visibleTypedFieldPaths']:
    try:field(r,path)
    except Exception:errs.append('FIELD_PATH:'+path)
   allowed=x['allowedToolOrRequestSelection']
   if allowed.get('authority')!='NONE' or allowed.get('readOnly') is not True:errs.append('AUTHORITY')
   if x.get('candidateLabelStatus')!='CANDIDATE_VISIBLE_ONLY_NOT_SEALED':errs.append('LABEL_STATUS')
   if domain=='catalog':
    prop={k:x[k] for k in ['action','focus','requestIds']}
    if prop!=ref['expectedProposal'] or any(allowed.get(k)!=v for k,v in prop.items()):errs.append('PROPOSAL_CONFLICT')
    if (x['action']=='ASK')!=(x['decisionCriterion']['status']=='CLARIFICATION_REQUIRED'):errs.append('CLARIFICATION_CONFLICT')
    key=canonical({k:x[k] for k in ['action','focus','requestIds','contextObligation','roleBindings','contextConstraintsAndHandoff','visibleSemanticGoal']})
    bytask[canonical(r['task'])].append((r['id'],key))
    sem[canonical([x['action'],x['focus'],x['requestIds'],x['contextObligation'],x['roleBindings']])]+=1
   if errs:bad.append({'id':r['id'],'issues':errs})
  inconsistent=[{'caseIds':[k for k,_ in v]} for v in bytask.values() if len(set(h for _,h in v))>1]
  result={'domain':domain,'cases':len(rows),'evidenceChecksPassed':len(rows)-len(bad),'evidenceIssues':bad,'typedPairDistinct':len(curr),'typedPairRepeatGroups':repeats,'withinBatchRedundantFamilies':sum(len(v)-1 for v in curr.values()),'crossPriorRepeatedFamilies':sum(len(v) for h,v in curr.items() if h in prev),'sameVisibleTaskInconsistentLabels':inconsistent,'catalogLabelCombinationCount':len(sem) if domain=='catalog' else None,'semanticCertified':False}
  results.append(result)
  print(domain,{k:result[k] for k in ['evidenceChecksPassed','typedPairDistinct','withinBatchRedundantFamilies','crossPriorRepeatedFamilies']},'inconsistent',len(inconsistent),flush=True)
r={'schema':'dh-r55-gemini-b004-visible-screen/v1','status':'VISIBLE_EVIDENCE_AND_TYPED_PAIR_SCREEN_CANDIDATE_ONLY','rootSHA256':receipt['root']['sha256'],'cases':6000,'evidenceChecksPassed':sum(x['evidenceChecksPassed'] for x in results),'distinctTypedPairs':sum(x['typedPairDistinct'] for x in results),'withinBatchRedundantFamilies':sum(x['withinBatchRedundantFamilies'] for x in results),'crossPriorRepeatedFamilies':sum(x['crossPriorRepeatedFamilies'] for x in results),'results':results,'limitations':'Exact snippet and resolvable typed paths do not establish that label meaning follows the evidence; typed pairs exclude question/language and distinguish scope/world. Exact duplicate screening only, not semantic near-duplicate isolation or independent mechanism count. No label qualified.','admitted':0,'heldout':'NOT_READ'}
(root/'visible-screen.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:v for k,v in r.items() if k!='results'}))
