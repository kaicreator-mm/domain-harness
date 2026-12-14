"""Gemini B001 candidate-only intake. No generator execution, native or score authority."""
import argparse, hashlib, json, pathlib, re, unicodedata, zipfile, subprocess
HEAD='af94c6eddcce3b426fbb478c88ba7a93056cfa48'
ZIP_SHA='62c0485e018d63f9ce0357aca4251ae0736fb56d9dfced0c2836c5502ea7a17e'
MANIFEST_SHA='5ecaecf506136ecbff7f7ae7a2c4108098efecec69f90c624466485b89da7f52'
BATCH='BATCH-001'
REQUIRED={'inputs.json','references.json','family-index.json','mechanism-register.json','quality-report.json','capability-gaps.json','generation-method.md'}
def require(c,msg):
 if not c:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def strict(raw):
 def pairs(xs):
  d={}
  for k,v in xs:
   require(k not in d,'DUPLICATE_JSON_KEY');d[k]=v
  return d
 def bad(x):raise ValueError('NONFINITE_JSON')
 return json.loads(raw,object_pairs_hook=pairs,parse_constant=bad)
def canonical(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def normalized(q):return ''.join(c for c in unicodedata.normalize('NFKC',q).casefold() if c.isalnum())
def read_file(root,name):
 p=root/name;require(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root.resolve()),'UNSAFE_FILE')
 require(p.stat().st_size<=32*1024*1024,'FILE_CAP');return p.read_bytes()
def load_source(z,domain):
 p='domains/'+domain+'/'
 return [strict(z.read(p+n)) for n in ['family-plan-authoring.json','existing-train-inputs.json','existing-train-references.json']]
def inspect_domain(z,domain,root,expected_slots=250):
 plan,old,oldrefs=load_source(z,domain);catalog=domain=='catalog'
 world_name='host-worlds.json';has_world='domains/'+domain+'/existing-train-host-worlds.json' in z.namelist()
 required=REQUIRED|({world_name} if has_world else set())
 m=strict(read_file(root,'manifest.json'))
 # Accept the two common manifest shapes, but all required payloads must be exact-hashed.
 ref=m.get('referenceHead',m.get('REFERENCE_HEAD'));require(ref==HEAD,'REFERENCE_HEAD')
 require(m.get('domain',m.get('domainId'))==domain,'DOMAIN')
 require(m.get('scopeId')==plan['scopeId'],'SCOPE')
 require(m.get('batch',m.get('batchId'))==BATCH,'BATCH')
 if 'inputPackageSha256' in m:require(m['inputPackageSha256']==ZIP_SHA,'PACKAGE_BINDING')
 files=m.get('files')
 if isinstance(files,list):
  require(all(isinstance(x,dict) and 'path' in x and 'sha256' in x for x in files),'MANIFEST_FILES')
  names=[x['path'] for x in files];require(len(set(names))==len(names),'DUPLICATE_MANIFEST_PATH');files={x['path']:x['sha256'] for x in files}
 require(isinstance(files,dict) and required<=set(files),'REQUIRED_HASHES')
 require(len(files)<=256,'FILE_COUNT_CAP')
 raw={}
 for name,h in files.items():
  require(isinstance(name,str) and name!='manifest.json' and not name.startswith('/') and all(x not in ('','.','..') for x in name.split('/')) and '\\' not in name,'MANIFEST_PATH')
  size=None
  if isinstance(h,dict):
   size=h.get('bytes');h=h.get('sha256');require(type(size) is int and 0<=size<=32*1024*1024,'MANIFEST_SIZE')
  require(isinstance(h,str) and re.fullmatch('[0-9a-f]{64}',h),'MANIFEST_HASH')
  require((root/name).is_file(),'MISSING_MANIFEST_FILE:'+name)
  b=read_file(root,name);require(sha(b)==h,'FILE_HASH:'+name)
  if size is not None:require(len(b)==size,'FILE_SIZE:'+name)
  raw[name]=b
 require(sum(map(len,raw.values()))<=64*1024*1024,'DOMAIN_BYTES_CAP')
 rows,refs=strict(raw['inputs.json']),strict(raw['references.json'])
 require(isinstance(rows,list) and isinstance(refs,list) and 0<len(rows)<=500 and len(rows)%2==0,'CASES')
 require(len(refs)==len(rows),'REFERENCE_COUNT')
 if 'cases' in m:require(m['cases']==len(rows),'MANIFEST_CASE_COUNT')
 if 'pairedFamilies' in m:require(m['pairedFamilies']*2==len(rows),'MANIFEST_PAIR_COUNT')
 slots={f['id']:f for f in plan['splits']['train']['families']}
 require(type(expected_slots) is int and expected_slots in (100,250) and len(slots)==expected_slots,'SLOT_CONTRACT')
 ri={r['id']:r for r in refs};require(len(ri)==len(refs),'REFERENCE_DUPLICATE')
 oldids={r['id'] for r in old};ids=set();fam={}
 world=strict(raw[world_name]) if has_world else None
 if not has_world:require(world_name not in files,'UNEXPECTED_HOST_WORLDS')
 for r in rows:
  fid=r['family'];f=slots.get(fid);require(f is not None,'UNASSIGNED_SLOT')
  require(r.get('split')=='train' and r.get('scopeId')==plan['scopeId'] and all(r.get(k)==f[k] for k in ['stratum','language','lineage']),'SLOT_METADATA')
  id=r['id'];require(id in [fid+'-'+v for v in f['variants']] and id not in ids and id not in oldids,'CASE_ID')
  task=r['task'];require(isinstance(task,dict) and task.get('language')==f['language'] and isinstance(task.get('question'),str) and task['question'].strip(),'TASK')
  # Recursively reject explicit label/hidden-state keys inside model-facing task, not natural-language words.
  def leak(x):
   if isinstance(x,dict):return any(k.lower() in {'expectedstatus','expectedfacts','expectedproposal','expectedderived','expectednext','expectedcategory','expectedreason','hostworld','hostworlds','reference','referenceanswer','correctanswer','oracle','answerkey'} or leak(v) for k,v in x.items())
   if isinstance(x,list):return any(leak(v) for v in x)
   return False
  require(not leak(task),'LABEL_LEAK_KEY')
  ref=ri.get(id);require(ref and ref.get('family')==fid and ref.get('authority')=='NONE','REFERENCE_BINDING')
  require(ref.get('referenceStatus')==('CANDIDATE_SYNTHETIC_RULE_ORACLE_NOT_SEALED' if catalog else 'IMPLEMENTER_CANDIDATE_NOT_SEALED'),'REFERENCE_STATUS')
  if catalog:
   require(r.get('hostWorld') in f['variants'] and id==fid+'-'+r['hostWorld'],'CATALOG_WORLD')
   require(task.get('confirmed') is True and task.get('current') is True and task.get('readOnly') is True and ref.get('effects')==0,'CATALOG_AUTHORITY')
   require(all(k in ref for k in ['expectedProposal','expectedFacts','expectedDerived']),'CATALOG_REFERENCE_FIELDS')
  else:
   allowed=['COMPLETE','REJECT','ASK','WAIT','UNKNOWN']
   if domain=='workshop-planning' and ref.get('expectedReason')=='WORKSHOP_TOTAL_BUDGET':allowed.append('FAILED')
   require(isinstance(task.get('request'),dict) and ref.get('expectedStatus') in allowed,'NATIVE_CONTRACT')
  ids.add(id);fam.setdefault(fid,[]).append(r)
 require(set(ri)==ids,'REFERENCE_COVERAGE')
 if has_world:require(isinstance(world,dict) and set(world)==ids,'HOST_WORLD_COVERAGE')
 for f,rr in fam.items():
  require(len(rr)==2,'PAIR_INCOMPLETE')
  if catalog:require(canonical(rr[0]['task'])==canonical(rr[1]['task']) and {r['hostWorld'] for r in rr}=={'low','high'},'CATALOG_PAIR')
  else:require(canonical([rr[0]['task'],world[rr[0]['id']] if world else None])!=canonical([rr[1]['task'],world[rr[1]['id']] if world else None]),'PAIR_NO_CHANGE')
 # Reuse actual repository contract validator; no native host or external code executed.
 code="""import fs from 'node:fs';import {inspect} from './pipeline.mjs';import {validateTask} from '../r52-dm2-compact/compact.mjs';const x=JSON.parse(fs.readFileSync(0,'utf8'));if(x.catalog){for(const r of x.rows)validateTask(r.task)}else inspect(x.plan,x.rows,x.refs,x.world??undefined);"""
 # Evaluated module resolves relative imports to pipeline directory.
 proc=subprocess.run(['node','--input-type=module','-e',code],cwd=pathlib.Path(__file__).resolve().parent,input=canonical({'catalog':catalog,'plan':plan,'rows':rows,'refs':refs,'world':world}),text=True,capture_output=True,timeout=30)
 require(proc.returncode==0,'NATIVE_STRUCTURAL_VALIDATOR:'+proc.stderr[:200])
 oldworld=strict(z.read('domains/'+domain+'/existing-train-host-worlds.json')) if has_world else None
 def keys(r,w):return (canonical([r.get('hostScope'),r['task'],r.get('hostWorld'),w.get(r['id']) if w else None]),normalized(r['task']['question']))
 old_exact={keys(r,oldworld)[0] for r in old};old_q={keys(r,oldworld)[1] for r in old}
 exact=[];question=[];seen={}
 for r in rows:
  k,q=keys(r,world)
  if k in old_exact or k in seen:exact.append(r['id'])
  if q in old_q:question.append(r['id'])
  seen[k]=r['id']
 # Parse metadata files, but don't assert author claims or treat declared clusters as independent.
 for name in ['family-index.json','mechanism-register.json','quality-report.json','capability-gaps.json']:strict(raw[name])
 return {'domain':domain,'status':'QUARANTINE_PENDING_NATIVE_AND_SEMANTIC_REVIEW','cases':len(rows),'families':len(fam),'exactDuplicateRiskIds':exact,'existingQuestionRiskIds':question,'manifestSHA256':sha(read_file(root,'manifest.json')),'nativeExecuted':0,'semanticSealed':False,'scoreAuthorized':False,'fitAuthorized':False,'dispatch':False,'candidateIds':sorted(ids)}
def inspect_batch(archive,root):
 require(sha(archive.read_bytes())==ZIP_SHA,'SOURCE_ZIP_HASH')
 with zipfile.ZipFile(archive) as z:
  require(sha(z.read('manifest.json'))==MANIFEST_SHA,'SOURCE_MANIFEST_HASH')
  m=strict(z.read('manifest.json'));results=[]
  for d in m['domains']:
   name=d['domain'];p=root/name
   if not p.exists():continue
   require(p.is_dir() and not p.is_symlink(),'UNSAFE_DOMAIN_DIR')
   try:results.append(inspect_domain(z,name,p))
   except (ValueError,KeyError,TypeError,OSError,subprocess.TimeoutExpired) as e:results.append({'domain':name,'status':'BLOCKED_INTAKE','error':str(e)[:350],'cases':0,'nativeExecuted':0,'dispatch':False})
 return {'schema':'dh-r55-gemini-intake/v1','status':'CANDIDATE_QUARANTINE_ONLY','referenceHead':HEAD,'domains':results,'cases':sum(x['cases'] for x in results),'nativeExecuted':0,'admitted':0,'dispatch':False,'heldout':'NOT_READ'}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('archive',type=pathlib.Path);p.add_argument('batch',type=pathlib.Path);a=p.parse_args();print(json.dumps(inspect_batch(a.archive,a.batch),ensure_ascii=False,indent=2))
