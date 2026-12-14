"""Actual paired output-head SGD on native single-label logits, train only."""
import pathlib,json,sys,csv,collections,time,os,hashlib
import numpy as np
import gguf
import r54_native_2b as rt
H=pathlib.Path(__file__).resolve().parent;P=pathlib.Path(sys.argv[1]);O=pathlib.Path(sys.argv[2])
p=json.loads((H/'adapt06-fit-protocol.json').read_bytes())
assert rt.sha(H/'adapt06-fit-protocol.json')=='098481ab2b18658b971b93939a18a0ef0d1915e510555f24dda915c33a35fe39'
assert rt.sha(H/'capture')=='a584f1f17c02d796d0a1d35930a16012a20d1341079236f7a78bc447e6df8d34'
assert rt.sha(H/'render-meta.json')=='0bc58821fecdf40b2061b2e546e8c2b61641479f4ec71caf23cc9067c8b24bb7'
assert rt.sha(H/'manifest.txt')=='ec3bd32a82ace53d8b9ed7c21dfe6229d6ddfae00245283d5a0757d414cb88d6'
D,V,R=2048,130560,4
labels='SOIU';C=np.array(p['costMatrix'],dtype=np.float64);lam=p['riskLambda'];ids=np.array([p['labelIds'][k] for k in labels])
def load(path):
 rec=json.loads((path/'receipt.json').read_bytes());assert rec['status']=='CAPTURE_PASS' and rec['baseAfter']==p['modelSHA256'] and not rec['evaluationLabelsRead']
 for n,h in rec['files'].items():assert rt.sha(path/n)==h,n
 start=json.loads((path/'start.json').read_bytes());assert start['protocolSHA256']==rt.sha(H/'adapt06-fit-protocol.json') and start['manifestSHA256']==rt.sha(H/'manifest.txt') and start['renderMetaSHA256']==rt.sha(H/'render-meta.json') and start['binarySHA256']==rt.sha(H/'capture')
 assert start['arm']==rec['arm']
 meta=json.loads((H/'render-meta.json').read_bytes());source=json.loads((H/'adapt06-fit-train.json').read_bytes())['rows']
 rows=list(csv.DictReader((path/'capture.tsv').open(),delimiter='\t'));assert len(rows)==len(meta)==len(source)==96
 native={};eog={}
 for x in csv.DictReader((path/'tokens.tsv').open(),delimiter='\t'):
  k=(x['row'],x['sequence']);a=native.setdefault(k,[]);assert int(x['index'])==len(a);a.append(int(x['token']));eog.setdefault(k,[]).append(int(x['eog']))
 y=[];w=[];lengths={}
 for x,m,s in zip(rows,meta,source):
  k=m['captureId'];pr=native[(k,'prompt')];f=native[(k,'full')]
  assert m['id']==s['id'] and m['label']==s['label'] and m['classWeight']==s['classWeight']
  assert x['row']==k and int(x['position'])==int(x['promptTokens'])==len(pr) and int(x['sequenceTokens'])==len(f)
  assert f[:len(pr)]==pr and len(f)==len(pr)+2 and pr[0]==0 and pr.count(0)==1
  assert f[-2]==int(x['target'])==m['target']==p['labelIds'][s['label']] and not eog[(k,'full')][-2] and eog[(k,'full')][-1]
  assert int(x['dim'])==D and int(x['vocab'])==V
  y.append(labels.index(s['label']));w.append(m['classWeight']);lengths[s['id']]=len(pr)
 assert len(native)==192 and len(lengths)==96 and collections.Counter(labels[i] for i in y)==dict.fromkeys('SOIU',24)
 x=np.memmap(path/'capture.bin',dtype='<f4',mode='r',shape=(96,D+V));assert (path/'capture.bin').stat().st_size==96*(D+V)*4 and np.isfinite(x).all()
 return np.array(x[:,:D]),np.array(x[:,D:]),np.array(y),np.array(w,dtype=np.float64),lengths
def probs(z):
 z=z.astype(np.float64);u=z-z.max(1,keepdims=True);e=np.exp(u);return e/e.sum(1,keepdims=True)
def stats(z,y,w):
 P=probs(z);loss=-np.log(P[np.arange(len(y)),y]);v=P.argmax(1)
 risk=float(np.sum(P*C[y],axis=1).mean());return {'riskObjective':float(loss.mean())+lam*risk,'expectedSyntheticCost':risk,'conditionalCE':float(loss.mean()),'weightedConditionalCE':float(np.dot(w,loss)/w.sum()),'correct':int((v==y).sum()),'classes':{k:{'total':int((y==i).sum()),'correct':int(((y==i)&(v==i)).sum())} for i,k in enumerate(labels)},'confusion':dict(collections.Counter(labels[a]+'->'+labels[b] for a,b in zip(y,v)))}
def fullce(z,y):
 Z=z.astype(np.float64);mx=Z.max(1);return float(np.mean(np.log(np.exp(Z-mx[:,None]).sum(1))+mx-Z[np.arange(len(y)),ids[y]]))
def gradient_check():
 from numpy.testing import assert_allclose
 z=np.array([.2,-.6,.4,.1]);y=1;q=probs(z[None,:])[0];g=q.copy();g[y]-=1;g+=lam*q*(C[y]-q@C[y])
 def f(v):
  a=probs(v[None,:])[0];return -np.log(a[y])+lam*(a@C[y])
 eye=np.eye(4);fd=np.array([(f(z+1e-5*i)-f(z-1e-5*i))/2e-5 for i in eye]);assert_allclose(g,fd,atol=1e-8,rtol=1e-6)
def main():
 gradient_check()
 h,z,y,w,l=load(P);assert rt.sha(rt.MODEL)==p['modelSHA256']
 assert len(l)==96 and np.all(w==1)
 O.mkdir(exist_ok=False);base=z[:,ids];initial=stats(base,y,w);print('BASE',json.dumps(initial),flush=True)
 for arm in ['ordinary','cost']:
  t=time.monotonic();d=O/arm;d.mkdir();rng=np.random.default_rng(165);A=(rng.standard_normal((R,D))*.01).astype(np.float32);A0=A.copy();B=np.zeros((4,R),np.float32)
  weight=np.ones(len(y))/len(y)
  curve=[];grad=[]
  for _ in range(12):
   U=h@A.T;L=base+U@B.T;P4=probs(L);g=P4.copy();g[np.arange(len(y)),y]-=1
   if arm=='cost':g+=lam*P4*(C[y]-np.sum(P4*C[y],axis=1,keepdims=True))
   P4=g*weight[:,None]
   gB=(P4.T@U).astype(np.float32);gA=((P4@B).T@h).astype(np.float32)
   na=float(np.linalg.norm(gA));nb=float(np.linalg.norm(gB));assert np.isfinite(gA).all() and np.isfinite(gB).all()
   A-=.01*gA/max(1,na);B-=.15*gB/max(1,nb);grad.append([na,nb]);curve.append(stats(base+(h@A.T)@B.T,y,w))
  objective='conditionalCE' if arm=='ordinary' else 'riskObjective'
  assert curve[-1][objective]<initial[objective] and np.linalg.norm(A-A0)>0 and np.linalg.norm(B)>0
  Bfull=np.zeros((V,R),np.float32);Bfull[ids]=B
  assert np.count_nonzero(np.any(Bfull!=0,axis=1))<=4
  np.savez(d/'weights.npz',A=A,B=Bfull)
  writer=gguf.GGUFWriter(d/'adapter.gguf','llama');writer.add_type('adapter');writer.add_string('adapter.type','lora');writer.add_float32('adapter.lora.alpha',float(R));writer.add_tensor('output.weight.lora_a',A);writer.add_tensor('output.weight.lora_b',Bfull);writer.write_header_to_file();writer.write_kv_data_to_file();writer.write_tensors_to_file();writer.close()
  pred=z.copy();pred[:,ids]+= (h@A.T)@B.T
  rec={'status':'CPU_FIT_PASS_NATIVE_PENDING','arm':arm,'seed':165,'updates':12,'rank':R,'storedParameters':int(A.size+Bfull.size),'activeParameters':int(A.size+B.size),'trainPositions':96,'objective':objective,'initial':initial,'final':curve[-1],'curve':curve,'gradientNorms':grad,'deltaANorm':float(np.linalg.norm(A-A0)),'deltaBNorm':float(np.linalg.norm(B)),'deltaMaxAbs':float(np.max(np.abs(pred-z))),'fullVocabularyCE':[fullce(z,y),fullce(pred,y)],'adapterSHA256':rt.sha(d/'adapter.gguf'),'weightsSHA256':rt.sha(d/'weights.npz'),'baseSHA256':rt.sha(rt.MODEL),'captureReceiptSHA256':rt.sha(pathlib.Path(sys.argv[1])/'receipt.json'),'seconds':time.monotonic()-t,'evaluationLabelsRead':False,'qualification':'NOT_QUALIFIED'}
  rt.save(d/'fit.json',rec);print(arm,json.dumps({k:v for k,v in rec.items() if k not in ['curve','gradientNorms']}),flush=True)
if __name__=='__main__':main()
