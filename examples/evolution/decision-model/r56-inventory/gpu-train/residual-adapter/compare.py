"""Actual paired semantic comparison of full transfer and compressed rank4."""
import pathlib,sys,json,hashlib
P=pathlib.Path
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 base=P.home()/'.cache/domain-harness/v01110';out=P(sys.argv[1])
 p=base/'r56-repair-transfer01/transfer.json';q=base/'r56-repair-residual01/dev.json'
 assert sha(p)=='9a8169e690134d636cd3f80fdf75cc9ca07fcd923175c88f733b3634b6ef772f'
 assert sha(q)=='97c665aee3af2ba3aa837780ad647c01fb2bf305203bb4497b714c60448db4e9'
 a,b=map(lambda x:json.loads(x.read_bytes()),(p,q))
 assert a['panelSHA256']==b['panelSHA256']
 x={r['id']:r for r in a['metrics']['detail']};y={r['id']:r for r in b['metrics']['detail']}
 assert x.keys()==y.keys() and all(x[k]['target']==y[k]['target'] for k in x)
 import math
 dif=[abs(v-w) for k in x for v,w in zip(a['raw'][k],b['raw'][k])]
 r={'rows':len(x),'identicalPredictions':sum(x[k]['prediction']==y[k]['prediction'] for k in x),'gained':sum(not x[k]['exact'] and y[k]['exact'] for k in x),'lost':sum(x[k]['exact'] and not y[k]['exact'] for k in x),'logitMeanAbsDelta':sum(dif)/len(dif),'logitMaxAbsDelta':max(dif),'fullResultSHA256':sha(p),'compressedResultSHA256':sha(q),'scope':'EXPOSED_AUTHOR_DIAGNOSTIC_ONLY'}
 out.write_text(json.dumps(r,indent=2));print(json.dumps(r))
if __name__=='__main__':main()
