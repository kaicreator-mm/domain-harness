"""Train-only label/target token distribution audit. No evaluation labels, no new fit."""
import pathlib,json,collections,hashlib,math,sys
h=pathlib.Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
s=h/'adapt04-sealed';t=read(s/'train-supervision.json')['rows'];p=read(s/'pilot-train-supervision.json')['rows'];pre=read(s/'token-preflight.json');sig=read(h/'adapt04-actual/signal.json')
assert sha(s/'train-supervision.json')=='1457ef39ec990b6fcdf10bd5d26743eb8f5a626e6daf90039d366f4b111b70f4'
assert sha(h/'adapt04-actual/signal.json')=='097e3a7b7f147e39ce9c66caa922e70cf34da21df5fa3ddda5e3b26dbb56f9a9'
tok={r['id']:r for r in pre['train']};assert len(t)==64 and len(p)==8 and len(tok)==64
def summarize(rows):
 labels=collections.Counter();tokens=collections.Counter();strings=collections.Counter();distinct=set();by=collections.defaultdict(collections.Counter)
 for r in rows:
  v=json.loads(r['target']);assert len(v)==3 and all(len(x)==10 and set(x)<=set('SOIU') for x in v)
  labels.update(''.join(v));strings.update(v);distinct.add(r['target'])
  z=tok[r['id']]['assistantTargetTokenIds'];tokens.update(z);by[r['recipe']].update(''.join(v))
 return {'rows':len(rows),'labelPositions':sum(labels.values()),'labels':dict(labels),'targetTokens':sum(tokens.values()),'uniqueTokenIds':len(tokens),'mostFrequentTokens':tokens.most_common(10),'uniqueTargetStrings':len(distinct),'allIrrelevantSpanStrings':strings['IIIIIIIIII'],'spanStrings':sum(strings.values()),'byRecipe':{k:dict(v) for k,v in by.items()}}
a=summarize(t);b=summarize(p)
assert a['labelPositions']==1920 and b['labelPositions']==240 and b['targetTokens']==158
ms=sig['metrics'];assert len(ms)==158
# Stable target-id grouping shows frequency/CE concentration, not character attribution.
freq=collections.defaultdict(list)
for r in ms:freq[r['target']].append(r)
loss=[]
for k,v in sorted(freq.items(),key=lambda kv:-len(kv[1])):
 loss.append({'tokenId':k,'count':len(v),'meanCE':sum(x['ce'] for x in v)/len(v),'totalCE':sum(x['ce'] for x in v),'top1Correct':sum(x['target']==x['top1'] for x in v)})
total=sum(x['ce'] for x in ms)
assert math.isclose(total/158,sig['meanCE'],abs_tol=1e-12)
out={'schema':'dh-r55-adapt04-train-objective-audit/v1','status':'ACTUAL_TRAIN_ONLY_OBJECTIVE_DISTRIBUTION_AUDIT','full':a,'pilot':b,'tokenLossConcentration':loss,'topFrequencyTokenLossShare':loss[0]['totalCE']/total,'sourceSignalSHA256':sha(h/'adapt04-actual/signal.json'),'fitUpdates':0,'evaluationLabelsRead':False,'limits':'Token frequency and teacher-forced CE only; token IDs are not one-to-one evidence labels. No causal attribution to imbalance or new adaptation gain. Next verify exact token-piece to character-position alignment or use per-claim output serialization in a separately frozen prospective experiment.'}
print(json.dumps(out,indent=2))
