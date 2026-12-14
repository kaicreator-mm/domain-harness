import pathlib,json,hashlib,csv,sys,collections
import numpy as np
h=pathlib.Path(sys.argv[1]);v=h.parent;b=v/'r55-adapt05-native-base-01'
def sha(p):
 m=hashlib.sha256()
 with p.open('rb') as f:
  for x in iter(lambda:f.read(8*1024*1024),b''):m.update(x)
 return m.hexdigest()
r=json.loads((h/'actual/receipt.json').read_bytes());assert r['status']=='PARITY_CAPTURE_PASS'
for n,d in r['files'].items():assert sha(h/'actual'/n)==d
old=json.loads((b/'receipt.json').read_bytes());assert sha(b/'receipt.json')=='8ffa0ba0b23ba3763c80766193d4201be3cf33c78a414214eb20c8016033a24a'
assert sha(b/'capture.bin')==old['files']['capture.bin']
m=json.loads((v/'r55-adapt05-native-01/render-meta.json').read_bytes());idx={x['id']:i for i,x in enumerate(m)}
z=np.memmap(b/'capture.bin',dtype='<f4',mode='r',shape=(240,2048+130560))
meta=json.loads((h/'parity/render-meta.json').read_bytes());hist=json.loads((h/'historical-result.json').read_bytes());hp={r['id']:r['atomic'] for r in hist['details']}
w=json.loads((h/'historical-prompt-witness.json').read_bytes())
rows=list(csv.DictReader((h/'actual/scores.tsv').open(),delimiter='\t'));assert len(rows)==len(meta)==24
matches=[];errs=[]
for row,a in zip(rows,meta):
 id=a['id'];assert row['row']==a['captureId'] and int(row['promptTokens'])==w[id]
 oldz=z[idx[id],2048:];scores=np.array([float(row[k]) for k in 'SOIU'])
 target=oldz[[72,68,62,74]];e=float(np.max(np.abs(scores-target)));errs.append(e)
 assert np.isfinite(scores).all() and e<.001 and int(row['fullArgmax'])==int(oldz.argmax())
 pred='SOIU'[int(scores.argmax())];assert pred==row['labelArgmax']
 matches.append({'id':id,'native':pred,'historicalGrammar':hp[id],'same':pred==hp[id],'maxLogitError':e})
n=sum(x['same'] for x in matches)
out={'status':'NATIVE_SCORE_PARITY_PASS' if n==24 else 'NATIVE_CAPTURE_PARITY_PASS_GENERATION_DIFFERENCE','historicalRows':24,'nativeLabelLogitParity':24,'historicalGrammarMatch':n,'maxLogitError':max(errs),'rows':matches,'freshEvaluationCalls':0,'limits':'Four-label argmax is a native classification interface, not a guarantee of grammar-constrained generation equivalence. Train-only historical scope.'}
(h/'actual/assessment.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out),flush=True)
