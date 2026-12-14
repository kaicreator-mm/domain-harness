"""Validate actual teacher-forced capture and calculate train-only full-vocabulary signal."""
import pathlib,json,csv,hashlib,sys,math,collections
import numpy as np
def require(b,m):
 if not b:raise ValueError(m)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
def read(p):return json.loads(p.read_bytes())
def score(directory,expected,targets):
 rows=list(csv.DictReader((directory/'capture.tsv').open(),delimiter='\t'))
 require(len(rows)==len(expected),'ROWS')
 require((directory/'capture.bin').stat().st_size==len(rows)*(3840+262144)*4,'CAPTURE_BYTES')
 require((directory/'internal.bin').stat().st_size==len(rows)*26880*4,'INTERNAL_BYTES')
 z=np.memmap(directory/'capture.bin',dtype='<f4',mode='r',shape=(len(rows),3840+262144))
 a=np.memmap(directory/'internal.bin',dtype='<f4',mode='r',shape=(len(rows),26880))
 metrics=[]
 for i,(row,e) in enumerate(zip(rows,expected)):
  got=(row['row'],int(row['position']),int(row['promptTokens']),int(row['sequenceTokens']),int(row['target']))
  require(got==e,'CAPTURE_ALIGNMENT')
  require(int(row['dim'])==3840 and int(row['vocab'])==262144,'SHAPE')
  require(np.isfinite(z[i]).all() and np.isfinite(a[i]).all(),'FINITE')
  x=np.array(z[i,3840:],dtype=np.float64);y=got[-1];require(0<=y<262144,'TARGET')
  v=x[y];top=int(np.argmax(x));x[y]=-np.inf;ce=float(np.logaddexp(0,np.logaddexp.reduce(x-v)))
  metrics.append({'row':got[0],'position':got[1],'target':y,'top1':top,'ce':ce,'p':math.exp(-ce),'margin':float(v-x.max()),'first':got[1]==got[2],'end':got[1]==got[3]-1})
 return metrics
def summarize(ms,groups,gate):
 # First output token may be fixed JSON punctuation; do not use it as the semantic signal.
 semantic=[m for m in ms if not m['first'] and not m['end']]
 non=[m for m in semantic if m['top1']!=m['target'] and m['p']<=.9]
 # Train-only non-saturation is technical evidence, not business-quality evidence.
 by=collections.Counter(m['row'] for m in non)
 return {'status':'TRAIN_SIGNAL_PASS' if len(non)>=gate and all(any(by[r]>0 for r in ids) for ids in groups.values()) else 'TRAIN_SIGNAL_FAIL','positions':len(ms),'interiorPositions':len(semantic),'nonSaturatedInterior':len(non),'rowsWithNonSaturatedInterior':len(by),'groupsWithSignal':sum(any(by[r]>0 for r in ids) for ids in groups.values()),'meanCE':float(np.mean([m['ce'] for m in ms])),'interiorMeanCE':float(np.mean([m['ce'] for m in semantic])),'metrics':ms,'fitUpdates':0,'evaluationLabelsRead':False}
def actual(H,O):
 r=read(O/'receipt.json');require(r['status']=='CAPTURE_RESOURCE_PASS_SIGNAL_PENDING','RESOURCE')
 for n,h in r['files'].items():require(sha(O/n)==h,'CAPTURE_FILE '+n)
 require(r['proposalSHA256']=='f3c729a32a1c4d72ce50746f8f30713ac91f192ce5844a987ae4d11871357bf8','PROPOSAL')
 for n,h in {'pilot-capture-bindings.json':'4e2d201cf594e1919bcb62bd2597db11b1505189a9362677871a5cdb653dea7d','tokens.tsv':'2c7a2ed9c0b0b8482ba4b315b08667def7022aa75e9f57fab125a708fcc0a084','pilot-train-supervision.json':'4a00c98be50848380a11ec7ced80f01052db07ea6325909aca196dd4e9cfe47a'}.items():require(sha(H/n)==h,'SOURCE '+n)
 t={}
 for line in (H/'tokens.tsv').read_text().splitlines():
  k,*v=line.split('\t');t[k]=list(map(int,v))
 bindings=read(H/'pilot-capture-bindings.json');pilot={r['id']:r for r in read(H/'pilot-train-supervision.json')['rows']}
 native={};eog={}
 for row in csv.DictReader((O/'tokens.tsv').open(),delimiter='\t'):
  key=(row['row'],row['sequence']);v=native.setdefault(key,[]);require(int(row['index'])==len(v),'TOKEN_INDEX');v.append(int(row['token']))
  eog.setdefault(key,[]).append(int(row['eog']))
 expected=[];groups=collections.defaultdict(list)
 for b in bindings:
  rid=b['captureId'];k=b['key'];p=t[k+'.prompt'];f=t[k+'.full']
  require(native[(rid,'prompt')]==p and native[(rid,'full')]==f,'NATIVE_TOKEN_PARITY')
  require(f[:len(p)]==p and f[0]==2 and f.count(2)==1 and f[-1]==106,'PREFIX_EOG')
  require(eog[(rid,'full')][-1]==1 and not any(eog[(rid,'full')][len(p):-1]),'NATIVE_EOG')
  for i in range(len(p),len(f)):expected.append((rid,i,len(p),len(f),f[i]))
  groups[pilot[b['id']]['group']].append(rid)
 require(len(expected)==158 and len(native)==16 and len(groups)==2 and all(len(v)==4 for v in groups.values()),'FIXED_DENOMINATOR')
 ms=score(O,expected,None);q=summarize(ms,groups,8);q.update(captureReceiptSHA256=sha(O/'receipt.json'),nativeTokenParity=True,scope='ADAPT04_TRAIN_ONLY_INTERIOR_TOKEN_SIGNAL_NOT_SEMANTIC_GAIN')
 return q
def regression(P):
 require(sha(P/'receipt.json')=='ea1ecf57c28196312eec2752a9eefdf7d1c4ee33c78805a08e61a14e16209e37','HISTORICAL_RECEIPT')
 r=read(P/'receipt.json')
 for n,h in r['files'].items():require(sha(P/n)==h,'HISTORICAL_FILE '+n)
 rows=list(csv.DictReader((P/'capture.tsv').open(),delimiter='\t'))
 expected=[(x['row'],int(x['position']),int(x['promptTokens']),int(x['sequenceTokens']),int(x['target'])) for x in rows]
 ms=score(P,expected,None);train=[m for m in ms if m['row'].startswith('T')]
 old=read(P/'signal.json');require(abs(float(np.mean([m['ce'] for m in train]))-old['trainCE64'])<1e-12,'HISTORICAL_CE_PARITY')
 return {'status':'REGRESSION_PASS','historicalTrainPositions':len(train),'historicalTrainCE':float(np.mean([m['ce'] for m in train])),'oldTrainCE':old['trainCE64'],'noNewModelOrFit':True}
if __name__=='__main__':
 result=regression(pathlib.Path(sys.argv[2])) if sys.argv[1]=='regression' else actual(pathlib.Path(sys.argv[2]),pathlib.Path(sys.argv[3]))
 print(json.dumps(result,indent=2))
