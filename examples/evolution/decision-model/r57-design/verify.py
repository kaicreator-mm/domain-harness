"""Non-dispatching review validation, exact source and changed-node boundaries."""
import pathlib as P,json,subprocess,hashlib,copy
p=P.Path(__file__).resolve().parent
H='705aea5d96ef61fd07ecab6aab0ed27d66c70846'
D='docs/product/DomainHarness_v0.11.10_TASK_DAG.json'
C='docs/product/DomainHarness_v0.11.10_TASK_DAG_R5_7_DM2_REVIEW.json'
def git(path):return subprocess.check_output(['git','show',H+':'+path])
def read(path):return json.loads(P.Path(path).read_text())
a=json.loads(git(D));b=read(C);e=read(p/'reconciliation.json');r=read(p/'recipes.json')
assert P.Path(D).read_bytes()==git(D)
assert b['status']=='CANDIDATE_R5_7_NOT_ACTIVE' and b['r5_7DM2']['dispatch'] is False
assert b['r5_7DM2']['qualification']=='NOT_QUALIFIED'
aa={n['id']:n for n in a['nodes']};bb={n['id']:n for n in b['nodes']}
assert len(aa)==len(bb)==68 and aa.keys()==bb.keys()
assert sum(len(n['depends']) for n in bb.values())==114
assert all(set(n['depends'])<=bb.keys() for n in bb.values())
done=set()
while len(done)<len(bb):
 nxt={i for i,n in bb.items() if i not in done and set(n['depends'])<=done}
 assert nxt,'CYCLE';done|=nxt
changed={'LR04B','LR05','M04-L2','M05-L','M04-QL','M06-L'}
for i,n in bb.items():
 x=copy.deepcopy(n)
 if i in changed:
  delta=x.pop('r5_7ResearchClosure');assert delta['legacyProductionContractRetained'] and x['status']==delta['status']
  x['status']=aa[i]['status']
 assert x==aa[i],i
for k,v in a.items():
 if k not in ('status','nodes'):assert b[k]==v,k
assert set(b)-set(a)=={'r5_7DM2'}
assert b['r5_7DM2']['historicalHolds']=={'ADAPT10':'HOLD_NO_RETRY_OR_CIRCUMVENTION','E67':'BLOCKED_NOT_RUN','#1859':'UNCHANGED'}
assert e['dispatch'] is False and r['dispatch'] is False
assert {x['id'] for x in e['rows']}==changed|{'M03-LA'}
assert e['evidence']==r['evidence']
refs=list(e['evidence'].values())+[f for x in r['recipes'] for f in x['implementation']]
for f in refs:
 assert f['head']==H and hashlib.sha256(git(f['path'])).hexdigest()==f['sha256'],f['path']
assert len(r['recipes'])==6
assert all(set(x['evidence'])<=e['evidence'].keys() for x in r['recipes'])
assert len(json.loads(git('examples/evolution/decision-model/experience-synthesis/deltas/r56-model-engineering.json'))['records'])==30
for src,counts in [(a,(44,10,45,11)),(b,(46,12,47,13))]:
 ns=src['nodes'];c=lambda n:n['status'].startswith('COMPLETE');t=lambda n:c(n) or n['status'].startswith('DONE')
 assert (sum(map(c,ns)),sum(c(n) for n in ns if n['role']=='DM2'),sum(map(t,ns)),sum(t(n) for n in ns if n['role']=='DM2'))==counts
assert bb['LR05']['depends']==['LR04B']
assert all(bb[i]['status']=='PENDING_DEPENDENCIES' for i in ['M05-L','M04-QL','M06-L'])
assert bb['M04-L2']['status'].startswith('IN_PROGRESS')
assert b['r5_7DM2']['researchCompletion']['failedCapabilityPass'] is False
print(json.dumps({'status':'R57_REVIEW_PROJECTION_PASS','nodes':68,'staticEdges':114,'changedResearchNodes':6,'exactSourceRefs':len(refs),'recipes':6,'oldCanonicalUnchanged':True,'proposedComplete':46,'proposedDM2Complete':12,'proposedTerminal':47,'proposedDM2Terminal':13,'dispatch':False,'qualification':False}))
