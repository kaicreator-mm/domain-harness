import hashlib,json,pathlib,time,resource,csv
import numpy as np,gguf
from gguf.quants import dequantize
P=pathlib.Path('r54-g12-a04-a05/attempt-01')
OUT=pathlib.Path(__file__).resolve().parent
M=pathlib.Path('tm02-dense-acquisition/gemma-4-12b/gemma-4-12b-it-qat-q4_0.gguf')
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8<<20),b''):h.update(b)
 return h.hexdigest()
def stat(a,b):
 d=np.asarray(a-b,dtype=np.float64)
 return dict(max=float(np.max(np.abs(d))),rms=float(np.sqrt(np.mean(d*d))),relative=float(np.linalg.norm(d)/max(np.linalg.norm(b),1e-15)))
t0=time.monotonic()
r=json.loads((P/'receipt.json').read_bytes())
assert r['status']=='TECH_PASS' and len(r['files'])==40 and all(sha(P/k)==v for k,v in r['files'].items())
assert sha(M)=='93567e57a8fe10b23569b9d9ec38cd005deedf71e29477c421a4b83f418a538b'
rd=gguf.GGUFReader(str(M)); ts={x.name:x for x in rd.tensors}
assert 'output.weight' not in ts and rd.fields['gemma4.embedding_length_per_layer_input'].contents()==0
eps=rd.fields['gemma4.attention.layer_norm_rms_epsilon'].contents(); cap=rd.fields['gemma4.final_logit_softcapping'].contents()
def weight(n):return np.asarray(dequantize(ts[n].data,ts[n].tensor_type),np.float32).reshape(-1)
def norm(x,w):return x/np.sqrt(np.mean(x*x,axis=1,keepdims=True)+eps)*w
raw=np.fromfile(P/'capture.bin',dtype='<f4').reshape(18,3840+262144)
h,z=raw[:,:3840],raw[:,3840:]
a=np.fromfile(P/'internal.bin',dtype='<f4').reshape(18,26880)
ffn,attn,lo=a[:,15360:19200],a[:,19200:23040],a[:,23040:]
scale=weight('blk.47.layer_output_scale.weight')
predlo=(attn+norm(ffn,weight('blk.47.post_ffw_norm.weight')))*scale
predh=norm(predlo,weight('output_norm.weight'))
targets=[int(x['target']) for x in csv.DictReader((P/'capture.tsv').open(),delimiter='\t')]
ids=np.unique(np.concatenate((np.random.default_rng(154).choice(262144,4096,replace=False),np.asarray(targets),np.argpartition(z,-64,axis=1)[:,-64:].reshape(-1))))
w=ts['token_embd.weight'];assert w.tensor_type.name=='Q6_K'
W=np.array(dequantize(w.data[ids],w.tensor_type),dtype=np.float32,copy=True)
def soft(x):return cap*np.tanh(x/cap)
# Q8_K activation reference, same signed max convention as ggml reference.
def q8k(x):
 a=x.reshape(-1,256); j=np.argmax(np.abs(a),axis=1)
 m=a[np.arange(len(a)),j,None]; inv=np.divide(np.float32(-127),m,out=np.zeros_like(m),where=m!=0)
 q=np.rint(a*inv).clip(-128,127)
 d=np.divide(np.float32(1),inv,out=np.zeros_like(inv),where=inv!=0)
 return (q*d).reshape(x.shape)
def q8_1(x,half):
 a=x.reshape(-1,32);mx=np.max(np.abs(a),axis=1,keepdims=True)
 d=mx/np.float32(127); u=np.divide(a,d,out=np.zeros_like(a),where=d!=0)
 q=np.copysign(np.floor(np.abs(u)+.5),u).clip(-127,127)
 if half:d=d.astype(np.float16).astype(np.float32)
 return (q*d).reshape(x.shape)
metrics={}
for name,x in [('FP32',h),('Q8_K_REFERENCE',q8k(h)),('Q8_1_F32',q8_1(h,False)),('Q8_1_F16',q8_1(h,True)),('FP32_PREDICTED_SUFFIX',predh)]:
 p=x@W.T
 metrics[name]={'softcapped':stat(soft(p),z[:,ids]),'uncapped':stat(p,z[:,ids])}
rec=dict(status='ACTUAL_CAPTURE_DIAGNOSTIC_ONLY',priorReceiptSHA256=sha(P/'receipt.json'),captureSHA256=sha(P/'capture.bin'),internalSHA256=sha(P/'internal.bin'),modelSHA256='93567e57a8fe10b23569b9d9ec38cd005deedf71e29477c421a4b83f418a538b',positions=18,train=12,cal=6,headTensor='token_embd.weight',headType='Q6_K',layerScale=float(scale[0]),epsilon=eps,softcap=cap,layerOutput=stat(predlo,lo),hidden=stat(predh,h),nativeLayerToHidden=stat(norm(lo,weight('output_norm.weight')),h),sampledVocab=len(ids),sampledIdsSHA256=hashlib.sha256(ids.astype('<i4').tobytes()).hexdigest(),metrics=metrics,fitUpdates=0,newGPUAttempts=0,business='NOT_RUN',qualification='NOT_QUALIFIED',limits='Deterministic sampled head projection of real captured states; quant activation reference only, no native CUDA dispatch trace or adapter isolation test.',wallSeconds=time.monotonic()-t0,peakRSSMiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)
(OUT/'diagnostic.json').write_text(json.dumps(rec,indent=2)+'\n');print(json.dumps(rec),flush=True)
