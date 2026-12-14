"""Actual paired output-head SGD on native single-label logits, train only."""
import pathlib,json,sys,csv,collections,time,os,hashlib
import numpy as np
import gguf
import r54_native_2b as rt
H=pathlib.Path(__file__).resolve().parent;P=pathlib.Path(sys.argv[1]);O=pathlib.Path(sys.argv[2])
p=json.loads((H/'adapt05-native-protocol.json').read_bytes())
assert rt.sha(H/'adapt05-native-protocol.json')=='74d0c67c951a4876c6596322a9d69272a3d651c61c8e5f7955b206c7c8f2cac4'
assert rt.sha(H/'capture')=='221e76096bafe096a64eb84639e3ed0d55a0b52c8b0b3b0813237464ec82909f'
assert rt.sha(H/'render-meta.json')=='0330a7f647c284356d7bb20e3f32c492b5b143df12dcaeb11bc3acdb02337de3'
assert rt.sha(H/'manifest.txt')=='fffe4f0d6ac2f0a8151ba7f1fdaa098d488fe257aaffe2b8c6d99bcc9c6711c4'
D,V,R=2048,130560,4
labels='SOIU';ids=np.array([p['labelIds'][k] for k in labels])
def load(path):
 rec=json.loads((path/'receipt.json').read_bytes());assert rec['status']=='CAPTURE_PASS' and rec['baseAfter']==p['modelSHA256'] and not rec['evaluationLabelsRead']
 for n,h in rec['files'].items():assert rt.sha(path/n)==h,n
 start=json.loads((path/'start.json').read_bytes());assert start['protocolSHA256']==rt.sha(H/'adapt05-native-protocol.json') and start['manifestSHA256']==rt.sha(H/'manifest.txt') and start['renderMetaSHA256']==rt.sha(H/'render-meta.json') and start['binarySHA256']==rt.sha(H/'capture')
 assert start['arm']==rec['arm']
 meta=json.loads((H/'render-meta.json').read_bytes());source=json.loads((H/'adapt05-native-train.json').read_bytes())['rows']
 rows=list(csv.DictReader((path/'capture.tsv').open(),delimiter='\t'));assert len(rows)==len(meta)==len(source)==240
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
 assert len(native)==480 and len(lengths)==240 and collections.Counter(labels[i] for i in y)=={'I':216,'S':8,'O':16}
 x=np.memmap(path/'capture.bin',dtype='<f4',mode='r',shape=(240,D+V));assert (path/'capture.bin').stat().st_size==240*(D+V)*4 and np.isfinite(x).all()
 return np.array(x[:,:D]),np.array(x[:,D:]),np.array(y),np.array(w,dtype=np.float64),lengths
def probs(z):
 z=z.astype(np.float64);u=z-z.max(1,keepdims=True);e=np.exp(u);return e/e.sum(1,keepdims=True)
def stats(z,y,w):
 P=probs(z);loss=-np.log(P[np.arange(len(y)),y]);v=P.argmax(1)
 return {'conditionalCE':float(loss.mean()),'weightedConditionalCE':float(np.dot(w,loss)/w.sum()),'correct':int((v==y).sum()),'classes':{k:{'total':int((y==i).sum()),'correct':int(((y==i)&(v==i)).sum())} for i,k in enumerate(labels)},'confusion':dict(collections.Counter(labels[a]+'->'+labels[b] for a,b in zip(y,v)))}
def fullce(z,y):
 Z=z.astype(np.float64);mx=Z.max(1);return float(np.mean(np.log(np.exp(Z-mx[:,None]).sum(1))+mx-Z[np.arange(len(y)),ids[y]]))
def main():
 h,z,y,w,l=load(P);assert rt.sha(rt.MODEL)==p['modelSHA256']
 witness=json.loads((H/'historical-prompt-witness.json').read_bytes())
 assert len(witness)==24 and all(l[k]==v for k,v in witness.items()),'HISTORICAL_PROMPT_LENGTH'
 O.mkdir(exist_ok=False);base=z[:,ids];initial=stats(base,y,w);print('BASE',json.dumps(initial),flush=True)
 for arm in ['unweighted','weighted']:
  t=time.monotonic();d=O/arm;d.mkdir();rng=np.random.default_rng(165);A=(rng.standard_normal((R,D))*.01).astype(np.float32);A0=A.copy();B=np.zeros((4,R),np.float32)
  weight=np.ones(len(y)) if arm=='unweighted' else w;weight/=weight.sum()
  curve=[];grad=[]
  for _ in range(12):
   U=h@A.T;L=base+U@B.T;P4=probs(L);P4[np.arange(len(y)),y]-=1;P4*=weight[:,None]
   gB=(P4.T@U).astype(np.float32);gA=((P4@B).T@h).astype(np.float32)
   na=float(np.linalg.norm(gA));nb=float(np.linalg.norm(gB));assert np.isfinite(gA).all() and np.isfinite(gB).all()
   A-=.01*gA/max(1,na);B-=.15*gB/max(1,nb);grad.append([na,nb]);curve.append(stats(base+(h@A.T)@B.T,y,w))
  objective='conditionalCE' if arm=='unweighted' else 'weightedConditionalCE'
  assert curve[-1][objective]<initial[objective] and np.linalg.norm(A-A0)>0 and np.linalg.norm(B)>0
  Bfull=np.zeros((V,R),np.float32);Bfull[ids]=B
  assert np.count_nonzero(np.any(Bfull!=0,axis=1))<=4
  np.savez(d/'weights.npz',A=A,B=Bfull)
  writer=gguf.GGUFWriter(d/'adapter.gguf','llama');writer.add_type('adapter');writer.add_string('adapter.type','lora');writer.add_float32('adapter.lora.alpha',float(R));writer.add_tensor('output.weight.lora_a',A);writer.add_tensor('output.weight.lora_b',Bfull);writer.write_header_to_file();writer.write_kv_data_to_file();writer.write_tensors_to_file();writer.close()
  pred=z.copy();pred[:,ids]+= (h@A.T)@B.T
  rec={'status':'CPU_FIT_PASS_NATIVE_PENDING','arm':arm,'seed':165,'updates':12,'rank':R,'storedParameters':int(A.size+Bfull.size),'activeParameters':int(A.size+B.size),'trainPositions':240,'objective':objective,'initial':initial,'final':curve[-1],'curve':curve,'gradientNorms':grad,'deltaANorm':float(np.linalg.norm(A-A0)),'deltaBNorm':float(np.linalg.norm(B)),'deltaMaxAbs':float(np.max(np.abs(pred-z))),'fullVocabularyCE':[fullce(z,y),fullce(pred,y)],'adapterSHA256':rt.sha(d/'adapter.gguf'),'weightsSHA256':rt.sha(d/'weights.npz'),'baseSHA256':rt.sha(rt.MODEL),'captureReceiptSHA256':rt.sha(pathlib.Path(sys.argv[1])/'receipt.json'),'seconds':time.monotonic()-t,'evaluationLabelsRead':False,'qualification':'NOT_QUALIFIED'}
  rt.save(d/'fit.json',rec);print(arm,json.dumps({k:v for k,v in rec.items() if k not in ['curve','gradientNorms']}),flush=True)
if __name__=='__main__':main()
