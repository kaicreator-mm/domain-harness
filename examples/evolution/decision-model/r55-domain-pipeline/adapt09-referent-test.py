import pathlib,json,importlib.util,copy,collections
h=pathlib.Path(__file__).resolve().parent
def load(n):
 s=importlib.util.spec_from_file_location(n,h/(n+'.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
m=load('adapt09-referent');reg=load('adapt06-claim-contract').registry()
def read(n):return json.loads((h/n).read_bytes())
refs=read('adapt09-tristate-reference.json')['rows'];vis=read('adapt09-tristate-visible.json')['rows'];fixtures=read('adapt09-tristate-trusted-fixtures.json')['pairs']
req={r['coordinate']:r['request'] for r in vis if r['view']=='direct'}
assert len(refs)==len(req)==108 and len(fixtures)==54
counts=collections.Counter();fail=collections.Counter()
for row in refs:
 x=req[row['id']];f=fixtures[row['pair']];r=f['record'];z=f['verifiedDigest']
 a=m.resolve(x,reg,r,z)
 assert a['route']=='DM0' and a['relevance']==row['relevance'];counts[a['relevance']]+=1
 bad=copy.deepcopy(r);bad['complete']=False
 wrong=copy.deepcopy(x);v=json.loads(wrong['messages'][1]['content']);v['span']['text']+=' changed';wrong['messages'][1]['content']=json.dumps(v)
 for k,args in [('missing',(x,reg,None,None)),('tampered',(x,reg,bad,z)),('incomplete',(x,reg,bad,m.digest(bad))),('wrongSource',(wrong,reg,r,z))]:
  assert m.resolve(*args)['route']=='DM2';fail[k]+=1
print(json.dumps({'status':'SYNTHETIC_TRUSTED_BINDING_FIXTURE_PASS','rows':108,'counts':dict(counts),'fallbackTests':dict(fail),'modelCalls':0,'limits':'Constructed structured facts and independent host-digest assumption; not extraction, authentication or semantic model accuracy; no production admission.'},indent=2))
