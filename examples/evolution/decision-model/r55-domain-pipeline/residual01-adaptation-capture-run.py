"""Single native capture attempt on the V100 host; no parameter updates."""
import pathlib,sys,json,subprocess,signal,time,os,re,csv
V=pathlib.Path.home()/'.cache/domain-harness/v01110'
B=V/'r54-g12-a04-a05/bundle-01'
sys.path.insert(0,str(B))
import r54_native_gemma_bos as rt
H=V/'r55-adapt04-vocab-only-01'
P=pathlib.Path(sys.argv[1]);O=pathlib.Path(sys.argv[2])
def req(x,m):
 if not x:raise RuntimeError(m)
p=json.loads(P.read_bytes());req(rt.sha(P)=='f3c729a32a1c4d72ce50746f8f30713ac91f192ce5844a987ae4d11871357bf8','PROPOSAL')
req(p['capturePlan']['rows']==8 and p['capturePlan']['targetTokens']==158 and p['fitAuthorized']==False,'SCOPE')
pins={'capture-adapt04':p['nativeBuild']['captureBinarySHA256'],'pilot-capture-manifest.txt':p['nativeBuild']['captureManifestSHA256'],'pilot-capture-bindings.json':p['pins']['adapt04-sealed/pilot-capture-bindings.json'],'token-preflight.json':p['pins']['adapt04-sealed/token-preflight.json'],'tokens.tsv':'2c7a2ed9c0b0b8482ba4b315b08667def7022aa75e9f57fab125a708fcc0a084'}
for n,h in pins.items():req(rt.sha(H/n)==h,'PIN '+n)
bindings=json.loads((H/'pilot-capture-bindings.json').read_bytes());req(len(bindings)==8,'BINDINGS')
manifest=(H/'pilot-capture-manifest.txt').read_text().splitlines();req(len(manifest)==24,'MANIFEST')
for i,r in enumerate(bindings):
 rid,a,b=manifest[i*3:i*3+3];req(rid==r['captureId'] and pathlib.Path(a)==H/'rendered'/(r['key']+'.prompt') and pathlib.Path(b)==H/'rendered'/(r['key']+'.full'),'PATH')
 req(rt.sha(pathlib.Path(a))==r['promptSHA256'] and rt.sha(pathlib.Path(b))==r['fullSHA256'],'RENDERED_PIN')
assets=rt.assets()
# A busy device is not an execution attempt; no new output directory is created.
with rt.lease() as initial:
 O.mkdir(parents=True,exist_ok=False)
 rt.save(O/'start.json',{'proposalSHA256':rt.sha(P),'pins':pins,'assets':assets,'initial':initial,'attempts':1})
 t=time.monotonic();err=None;metrics=None;final=None
 def deadline(*_):raise TimeoutError('CAPTURE_WALL_OR_SIGNAL')
 for s in [signal.SIGALRM,signal.SIGTERM,signal.SIGINT,signal.SIGHUP]:signal.signal(s,deadline)
 signal.alarm(155)
 with (O/'gpu.csv').open('w') as f,(O/'capture.log').open('wb') as log:
  monitor=subprocess.Popen(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits','-lms','100'],stdout=f,stderr=subprocess.DEVNULL);proc=None
  try:
   cmd=[str(H/'capture-adapt04'),str(rt.MODEL),str(H/'pilot-capture-manifest.txt'),str(O/'capture.bin'),str(O/'capture.tsv'),str(O/'tokens.tsv'),'-','0',str(O/'internal.bin')]
   env={k:v for k,v in os.environ.items() if not k.startswith('LLAMA_ARG_')};env.update(CUDA_VISIBLE_DEVICES='0',LD_LIBRARY_PATH=str(rt.SERVER.parent)+':'+str(rt.TOOLCHAIN/'lib')+':'+str(rt.TOOLCHAIN/'lib64'))
   proc=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=env);req(proc.wait(timeout=150)==0,'CAPTURE_EXIT')
  except Exception as e:err=type(e).__name__+': '+str(e)
  finally:
   signal.alarm(0)
   if proc:rt.stop(proc)
   rt.stop(monitor)
 wall=time.monotonic()-t
 ss=[int(x) for x in (O/'gpu.csv').read_text().splitlines() if x.strip().isdigit()];peak=max(ss,default=initial['usedMiB']);margin=min(initial['totalMiB']-peak,initial['freeMiB']-max(0,peak-initial['usedMiB']))
 try:final=rt.idle()
 except Exception as e:err=err or str(e)
 if not err:
  try:
   s=(O/'capture.log').read_text(errors='replace');req(re.search(r'offloaded\s+49/49\s+layers to GPU',s),'LAYERS')
   def buf(k):return [(n,float(v)) for n,v in re.findall(r'(\S+)\s+'+k+r' buffer size\s*=\s*([\d.]+)\s*MiB',s)]
   w,k=buf('model'),buf('KV');req(w and all(n=='CUDA0' or v==0 for n,v in w) and sum(v for n,v in w if n=='CUDA0')*1048576>=rt.TENSOR_BYTES*.99,'WEIGHTS');req(k and all(n=='CUDA0' or v==0 for n,v in k) and any(n=='CUDA0' and v>0 for n,v in k),'KV')
   req(set(re.findall(r'llama_context:\s*n_ctx\s*=\s*(\d+)',s))=={'1024'},'CONTEXT')
   metrics={'layers':49,'context':1024,'modelBuffersMiB':w,'kvBuffersMiB':k}
  except Exception as e:err=type(e).__name__+': '+str(e)
 ok=not err and final is not None and len(ss)>5 and margin>=1024 and wall<=180
 after=rt.sha(rt.MODEL);ok=ok and after==rt.MODEL_SHA
 r={'status':'CAPTURE_RESOURCE_PASS_SIGNAL_PENDING' if ok else 'CAPTURE_BLOCKED','error':err,'attempts':1,'gpuWallSeconds':wall,'initial':initial,'final':final,'peakMiB':peak,'headroomMiB':margin,'metrics':metrics,'baseAfter':after,'proposalSHA256':rt.sha(P),'files':{q.name:rt.sha(q) for q in O.iterdir() if q.is_file()},'fitUpdates':0,'evaluationLabelsRead':False}
 rt.save(O/'receipt.json',r);print(json.dumps(r),flush=True)
sys.exit(0 if ok else 1)
