import pathlib,json,hashlib,collections,sys
h=pathlib.Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=read(h/'adapt09-interaction-prospective-protocol.json');pred=read(pathlib.Path(sys.argv[1]))
for n,z in p['pins'].items():assert sha(h/n)==z,n
assert pred['weightSHA256']==p['pins']['adapt09-interaction-heads.json'] and pred['visibleSHA256']==p['pins']['adapt09-interaction-visible.json']
ref=read(h/'adapt09-interaction-reference.json')['rows'];rows=read(h/'adapt09-interaction-visible.json')['rows']
assert len(ref)==len(pred['rows'])==len(rows)==120 and [r['id'] for r in ref]==[r['id'] for r in pred['rows']]==[r['id'] for r in rows]
pairs=collections.defaultdict(list);groups=collections.defaultdict(list)
for i,r in enumerate(ref):pairs[r['pair']].append(i);groups[r['group']].append(i)
assert len(pairs)==60 and len(groups)==15
for v in pairs.values():
 assert len(v)==2
 a,b=[json.loads(rows[i]['request']['messages'][1]['content']) for i in v];assert a.pop('claim')!=b.pop('claim') and a==b
out={}
for arm in ('additive','crossKernel','literalRole','crossAndRole'):
 y=[r['predictions'][arm] for r in pred['rows']];ok=[z==r['relevance'] for z,r in zip(y,ref)]
 cls={k:{'correct':sum(ok[i] for i,r in enumerate(ref) if r['relevance']==k),'total':sum(r['relevance']==k for r in ref)} for k in ('RELATED','UNRELATED','UNKNOWN')}
 out[arm]={'correct':sum(ok),'total':120,'classes':cls,'macroRecall':sum(z['correct']/z['total'] for z in cls.values())/3,'exactPairs':sum(all(ok[i] for i in v) for v in pairs.values()),'exactGroups':sum(all(ok[i] for i in v) for v in groups.values()),'mechanisms':{k:{'correct':sum(ok[i] for i,r in enumerate(ref) if r['mechanism']==k),'total':sum(r['mechanism']==k for r in ref),'exactPairs':sum(all(ok[i] for i in v) for v in pairs.values() if ref[v[0]]['mechanism']==k)} for k in sorted({r['mechanism'] for r in ref})},'confusion':dict(collections.Counter(r['relevance']+'->'+z for r,z in zip(ref,y)))}
print(json.dumps({'status':'ACTUAL_FROZEN_LIGHTWEIGHT_PROSPECTIVE_COMPLETE_NOT_QUALIFIED','rows':120,'groups':15,'pairs':60,'metrics':out,'predictionSHA256':sha(pathlib.Path(sys.argv[1])),'modelCalls':0,'headUpdatesAfterFreeze':0,'qualification':'NOT_QUALIFIED','limits':'New author-created controls after model freeze; same claim families, not independent. Alias mapping and ordering visible in task context but prior kernels consume span/claim only, not question. This is a deliberate unchanged-input-path diagnostic, not a matched comparison to a full-context LLM.'},indent=2))
