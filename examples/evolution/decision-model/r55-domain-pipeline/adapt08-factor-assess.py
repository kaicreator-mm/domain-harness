"""Fixed no-fit direct/factor comparison. Gold factor substitutions are diagnostic only."""
import pathlib,json,hashlib,csv,collections,sys,math,itertools
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1])
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=read(h/'adapt08-factor-protocol.json')
for n,z in p['pins'].items():assert sha(h/n)==z,n
assert sha(h/'adapt08-factor-reference.json')==p['referenceSHA256']
src=read(h/'adapt08-factor-visible.json')['rows'];ref=read(h/'adapt08-factor-reference.json')
rs={r['id']:r for r in ref['rows']};assert len(rs)==96 and len(src)==384 and len(ref['groups'])==8
assert {i for g in ref['groups'] for i in g['members']}==set(rs)
assert all(len(g['members'])==12 for g in ref['groups'])
labels='SOIU';factors=('relevance','authority','polarity')
def compose(r,a,p):
 if r=='O':return 'I'
 if r!='S':return 'U'
 if a=='O':return 'I'
 if a!='S':return 'U'
 return p if p in 'SO' else 'U'
assert all(compose(*(r[k] for k in factors))==r['label'] for r in rs.values())
# All factor predictions are executed, no teacher forcing or score-dependent dispatch.
assert {r['coordinate'] for r in src}==set(rs)
for i in rs:
 v=[r for r in src if r['coordinate']==i];assert {r['arm'] for r in v}=={'direct',*factors}
 assert len({r['request']['messages'][1]['content'] for r in v})==1
rec=read(d/'base/receipt.json');start=read(d/'base/start.json')
assert rec['status']=='PROSPECTIVE_DIAGNOSTIC_PASS' and rec['prospectiveCalls']==384 and rec['final']['usedMiB']==0
assert rec['baseAfter']==p['modelSHA256'] and start['protocolSHA256']==sha(h/'adapt08-factor-protocol.json')
assert start['adapterSHA256'] is None and start['scale']=='0'
for n,z in rec['files'].items():assert sha(d/'base'/n)==z,n
assert start['renderMetaSHA256']==sha(d/'render-meta.json') and start['manifestSHA256']==sha(d/'manifest.txt') and start['binarySHA256']==sha(d/'scorer')
meta=read(d/'render-meta.json');rows=list(csv.DictReader((d/'base/scores.tsv').open(),delimiter='\t'));assert len(meta)==len(rows)==384
assert [x['id'] for x in meta]==[x['id'] for x in src] and [r['row'] for r in rows]==[m['captureId'] for m in meta]
pred=collections.defaultdict(dict);lengths=[]
for r,m,s in zip(rows,meta,src):
 z=[float(r[k]) for k in labels];assert all(math.isfinite(x) for x in z)
 pred[s['coordinate']][s['arm']]=labels[max(range(4),key=lambda i:z[i])]
 lengths.append(int(r['promptTokens']))
assert len(pred)==96 and all(len(v)==4 for v in pred.values())
direct={k:v['direct'] for k,v in pred.items()}
factored={k:compose(*(v[f] for f in factors)) for k,v in pred.items()}
def metric(pr,ids,field='label'):
 c=collections.Counter(rs[k][field]+'->'+pr[k] for k in ids)
 return {'correct':sum(c[k+'->'+k] for k in labels),'total':len(ids),'classes':{k:{'correct':c[k+'->'+k],'total':sum(v for j,v in c.items() if j.startswith(k+'->'))} for k in labels},'confusion':dict(c)}
def result(pr):
 return {'all':metric(pr,list(rs)),'mechanisms':{m:metric(pr,[k for k,r in rs.items() if r['mechanism']==m]) for m in sorted({r['mechanism'] for r in rs.values()})},'families':{f:metric(pr,[k for k,r in rs.items() if r['family']==f]) for f in sorted({r['family'] for r in rs.values()})},'exactGroups':sum(all(pr[k]==rs[k]['label'] for k in g['members']) for g in ref['groups'])}
z={f:metric({k:v[f] for k,v in pred.items()},list(rs),f) for f in factors}
oracles={}
for f in factors:
 a={k:compose(*(rs[k][g] if g==f else v[g] for g in factors)) for k,v in pred.items()};oracles[f]=metric(a,list(rs))
pairs=collections.Counter()
for k,r in rs.items():
 a=direct[k];b=factored[k];t=r['label'];pairs.update(repaired=int(a!=t and b==t),introduced=int(a==t and b!=t),changed=int(a!=b))
out={'schema':'dh-r55-adapt08-factor-no-fit-result/v1','status':'ACTUAL_AUTHOR_FACTOR_DIAGNOSTIC_COMPLETE_NOT_QUALIFIED','scope':'AUTHOR_CONTROL_NOT_INDEPENDENT','protocolSHA256':sha(h/'adapt08-factor-protocol.json'),'referenceSHA256':p['referenceSHA256'],'coordinates':96,'calls':384,'fitUpdates':0,'metrics':{'direct':result(direct),'factorized':result(factored)},'factorMetrics':z,'goldSingleFactorSubstitutionDiagnosticOnly':oracles,'pairs':dict(pairs),'promptTokenRange':[min(lengths),max(lengths)],'capture':rec,'qualification':'NOT_QUALIFIED','limits':'Author-defined synthetic panel. Different prompts and four calls total per coordinate; not equal compute budgets. No new model/head fit, no independent qualification, no causal attribution of all failures; oracle substitution is not deployable performance. U combines unresolved polarity and uncertainty; not a separately trained certainty head.'}
print(json.dumps(out,indent=2))
