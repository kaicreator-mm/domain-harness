"""Read-only query and exact source verification; never dispatches or authorizes work."""
import argparse, hashlib, json, pathlib, subprocess
H=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((H/n).read_bytes())
def git_read(head,p):return subprocess.check_output(['git','show',head+':'+p])
def digest(b):return hashlib.sha256(b).hexdigest()
def value_at(obj,pointer):
 for k in pointer.split('/')[1:]:
  k=k.replace('~1','/').replace('~0','~')
  obj=obj[int(k)] if isinstance(obj,list) else obj[k]
 return obj
def value_hash(obj):return digest(json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())
def verify_ref(ref,head,dag_path,dag):
 if ref['sourceHead']!=head:raise ValueError('SOURCE_HEAD')
 if 'pointer' in ref:
  if ref['path']!=dag_path:raise ValueError('POINTER_PATH')
  h=value_hash(value_at(dag,ref['pointer']))
 else:h=digest(git_read(head,ref['path']))
 if h!=ref['sha256']:raise ValueError('EVIDENCE_HASH')
def verify():
 i=read('source-index.json');c=read('methodology-catalog.json');head=i['sourceHead'];p=i['sourceDag']['path'];raw=git_read(head,p);d=json.loads(raw)
 assert digest(raw)==i['sourceDag']['sha256'] and head==c['sourceHead']
 assert subprocess.check_output(['git','rev-parse',head+'^{tree}']).decode().strip()==i['sourceTree']
 seen=set()
 for step in i['steps']:
  assert step['pointer'] not in seen;seen.add(step['pointer']);assert value_hash(value_at(d,step['pointer']))==step['sha256']
 for doc in i['documents']:
  b=git_read(head,doc['path']);assert digest(b)==doc['sha256'];lines=b.decode().splitlines()
  for s in doc['sections']:
   assert digest('\n'.join(lines[s['lineStart']-1:s['lineEnd']]).encode())==s['sha256']
 for asset in i['assets']:assert digest(git_read(head,asset['path']))==asset['sha256']
 for r in c['records']:
  assert r['authorization']=='NONE' and r['status']=='HISTORICAL_SYNTHESIS_REQUIRES_SCOPE_AUDIT'
  assert all(r[k] for k in ['id','trigger','observedEvidenceSummary','method','applicability','contraindications','action','invalidation','evidenceRefs'])
  for ref in r['evidenceRefs']:verify_ref(ref,head,p,d)
 assert len({r['id'] for r in c['records']})==len(c['records'])
 records=all_records()
 r56=verify_r56_inventory(records)
 return {"r56Inventory":r56,'totalCuratedRecords':len(records),'deltaRecords':len(records)-len(c['records']),'totalCuratedRefs':sum(len(r['evidenceRefs']) for r in records),'status':'SOURCE_IDENTITY_AND_STRUCTURE_PASS_NOT_SEMANTIC_QUALIFICATION','sourceHead':head,'versions':len(i['versions']),'documents':len(i['documents']),'sections':sum(len(a['sections']) for a in i['documents']),'steps':len(i['steps']),'assets':len(i['assets']),'curatedRecords':len(c['records']),'curatedRefs':sum(len(r['evidenceRefs']) for r in c['records']),'executionAuthorized':False}
def all_records():
 c=read('methodology-catalog.json')
 rows=list(c['records'])
 dag_path=read('source-index.json')['sourceDag']['path']
 for file in sorted((H/'deltas').glob('*.json')):
  delta=json.loads(file.read_bytes())
  if delta['schema']!='dh-methodology-delta/v1':raise ValueError('DELTA_SCHEMA')
  for r in delta['records']:
   if r['authorization']!='NONE' or r['status']!='HISTORICAL_SYNTHESIS_REQUIRES_SCOPE_AUDIT':raise ValueError('DELTA_AUTHORIZATION')
   if not all(r[k] for k in ['id','trigger','observedEvidenceSummary','method','applicability','contraindications','action','invalidation','evidenceRefs']):raise ValueError('DELTA_FIELDS')
   for ref in r['evidenceRefs']:
    head=ref['sourceHead']
    if len(head)!=40 or any(x not in '0123456789abcdef' for x in head):raise ValueError('DELTA_HEAD')
    dag=json.loads(git_read(head,dag_path)) if 'pointer' in ref else None
    verify_ref(ref,head,dag_path,dag)
   rows.append(r)
 if len({r['id'] for r in rows})!=len(rows):raise ValueError('DUPLICATE_ID')
 return rows
def verify_r56_inventory(records):
 # Source inventory identity and coverage, not semantic qualification.
 i=read('r56-evidence/source-index.json')
 assert i['schema']=='dh-r56-source-inventory/v1'
 head=i['sourceHead']
 assert subprocess.check_output(['git','rev-parse',head+'^{tree}']).decode().strip()==i['sourceTree']
 prefix='examples/evolution/decision-model/r56-inventory'
 expected=[]
 for line in subprocess.check_output(['git','ls-tree','-r',head,'--',prefix]).decode().splitlines():
  meta,path=line.split(chr(9),1);mode,kind,blob=meta.split()
  if kind=='blob':expected.append(dict(path=path,blob=blob))
 assert expected==i['trackedSources']
 by_id={}
 for entry in i['issueSnapshots']:
  assert entry['sourceHead']==i['issueSnapshotHead']
  raw=git_read(entry['sourceHead'],entry['path']);assert digest(raw)==entry['sha256']
  doc=json.loads(raw);assert doc['repo']=='kaicreator-mm/domain-harness' and doc['issue']==1857
  assert [c['id'] for c in doc['comments']]==entry['commentIds']
  for c in doc['comments']:
   assert c['id'] not in by_id and c['body'] and c['url'].endswith('#issuecomment-'+str(c['id']))
   by_id[c['id']]=(entry['sourceHead'],entry['path'],entry['sha256'])
 subset=[r for r in records if r['id'] in i['curatedRecordIds']]
 assert [r['id'] for r in subset]==i['curatedRecordIds'] and all(r['version']=='R5.6' for r in subset)
 used=set()
 for r in subset:
  refs={(x['sourceHead'],x['path'],x['sha256']) for x in r['evidenceRefs']}
  for cid in r['issueEvidenceIds']:
   assert by_id[cid] in refs
   used.add(cid)
 assert used==set(by_id)
 return {'status':'SOURCE_IDENTITY_AND_COVERAGE_PASS_NOT_QUALITY','trackedSources':len(expected),'issueComments':len(by_id),'curatedRecords':len(subset),'curatedRefs':sum(len(r['evidenceRefs']) for r in subset),'executionAuthorized':False}
def search(query,version=None):
 q=query.casefold().strip()
 if not q:raise ValueError('EMPTY_QUERY')
 return [r for r in all_records() if (not version or r['version']==version) and q in json.dumps(r,ensure_ascii=False).casefold()]
def reuse(record,scope_audited=False):
 # A synthesis can recommend a method, never provide current dispatch, qualification or asset reuse.
 return {'id':record['id'],'decision':'METHOD_CANDIDATE_REQUIRES_EXISTING_EXPERIENCE_CONTRACT' if scope_audited else 'REQUIRES_SCOPE_AUDIT','authorization':'NONE','next':record['action'],'limits':record['contraindications']}
if __name__=='__main__':
 a=argparse.ArgumentParser();s=a.add_subparsers(dest='cmd',required=True)
 s.add_parser('verify');q=s.add_parser('search');q.add_argument('keyword');q.add_argument('--version');q=s.add_parser('step');q.add_argument('pointer');q=s.add_parser('recommend');q.add_argument('id')
 x=a.parse_args();i=read('source-index.json');c=read('methodology-catalog.json')
 if x.cmd=='verify':o=verify()
 elif x.cmd=='search':o=search(x.keyword,x.version)
 elif x.cmd=='step':
  matches=[r for r in i['steps'] if r['pointer']==x.pointer]
  if len(matches)!=1:raise SystemExit('UNKNOWN_STEP')
  d=json.loads(git_read(i['sourceHead'],i['sourceDag']['path']));v=value_at(d,x.pointer);assert value_hash(v)==matches[0]['sha256'];o={'source':matches[0],'value':v}
 else:
  matches=[r for r in all_records() if r['id']==x.id]
  if len(matches)!=1:raise SystemExit('UNKNOWN_EXPERIENCE')
  o=reuse(matches[0])
 print(json.dumps(o,ensure_ascii=False,indent=2))
