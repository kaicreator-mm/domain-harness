"""Bounded native output-head capture. Same binary for base and adapter."""
import pathlib,sys,json,os,signal,subprocess,time,re
import r54_native_2b as rt
h=pathlib.Path(__file__).resolve().parent;p=json.loads((h/'adapt07-layer-protocol.json').read_bytes())
def req(x,msg):rt.require(x,msg)
for n,v in p['pins'].items():req(rt.sha(h/n)==v,'PIN '+n)
arm=sys.argv[1];out=pathlib.Path(sys.argv[2]);adapter=sys.argv[3];scale=sys.argv[4]
req(arm in ('base',) and ((arm=='base' and adapter=='-') or (arm!='base' and pathlib.Path(adapter).is_file())),'ARM')
req(scale==('0' if arm in ('base','zero') else '1'),'SCALE')
if arm!='base':req(rt.sha(pathlib.Path(adapter))==sys.argv[5],'ADAPTER_PIN')
req(rt.sha(h/'manifest.txt')==p['manifestSHA256'] and rt.sha(h/'render-meta.json')==p['renderMetaSHA256'],'RENDER_MANIFEST_PIN')
assets=rt.assets();meta=json.loads((h/'render-meta.json').read_bytes());manifest=(h/'manifest.txt').read_text().splitlines();req(len(meta)==96 and len(manifest)==288,'MANIFEST')
for i,r in enumerate(meta):
 k,a,b=manifest[i*3:i*3+3];req(k==r['captureId'] and rt.sha(pathlib.Path(a))==r['promptSHA256'] and rt.sha(pathlib.Path(b))==r['fullSHA256'],'RENDER_PIN')
with rt.lease() as initial:
 out.mkdir(parents=True,exist_ok=False);rt.save(out/'start.json',{'arm':arm,'assets':assets,'initial':initial,'protocolSHA256':rt.sha(h/'adapt07-layer-protocol.json'),'manifestSHA256':rt.sha(h/'manifest.txt'),'renderMetaSHA256':rt.sha(h/'render-meta.json'),'binarySHA256':rt.sha(h/'capture'),'adapterSHA256':None if adapter=='-' else rt.sha(pathlib.Path(adapter)),'scale':scale})
 t=time.monotonic();error=None;final=None;res=None
 def deadline(*_):raise TimeoutError('WALL_OR_SIGNAL')
 for s in (signal.SIGALRM,signal.SIGTERM,signal.SIGINT,signal.SIGHUP):signal.signal(s,deadline)
 signal.alarm(260)
 with (out/'gpu.csv').open('w') as f,(out/'capture.log').open('wb') as log:
  mon=subprocess.Popen(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits','-lms','100'],stdout=f,stderr=subprocess.DEVNULL);proc=None
  try:
   env={k:v for k,v in os.environ.items() if not k.startswith('LLAMA_ARG_')};env.update(CUDA_VISIBLE_DEVICES='0',LD_LIBRARY_PATH=str(rt.SERVER.parent)+':'+str(rt.TOOLCHAIN/'lib')+':'+str(rt.TOOLCHAIN/'lib64'))
   cmd=[str(h/'capture'),str(rt.MODEL),str(h/'manifest.txt'),str(out/'capture.bin'),str(out/'capture.tsv'),str(out/'tokens.tsv'),adapter,scale,str(out/'internal.bin')]
   proc=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=env);req(proc.wait(timeout=250)==0,'CAPTURE_EXIT')
  except Exception as e:error=type(e).__name__+': '+str(e)
  finally:
   signal.alarm(0)
   if proc:rt.stop(proc)
   rt.stop(mon)
 wall=time.monotonic()-t
 samples=[int(x) for x in (out/'gpu.csv').read_text().splitlines() if x.strip().isdigit()];peak=max(samples,default=initial['usedMiB']);margin=min(initial['totalMiB']-peak,initial['freeMiB']-max(0,peak-initial['usedMiB']))
 try:final=rt.idle()
 except Exception as e:error=error or str(e)
 if not error:
  try:
   s=(out/'capture.log').read_text(errors='replace');req(re.search(r'offloaded\s+43/43\s+layers to GPU',s),'LAYERS')
   def buf(k):return [(n,float(v)) for n,v in re.findall(r'(\S+)\s+'+k+r' buffer size\s*=\s*([\d.]+)\s*MiB',s)]
   w,k=buf('model'),buf('KV');req(w and all(n=='CUDA0' or v==0 for n,v in w) and sum(v for n,v in w if n=='CUDA0')*1048576>=rt.TENSOR_BYTES*.99,'WEIGHTS');req(k and all(n=='CUDA0' or v==0 for n,v in k),'KV')
   req(set(re.findall(r'llama_context:\s*n_ctx\s*=\s*(\d+)',s))=={'1024'},'CTX');res={'layers':43,'context':1024,'weights':w,'kv':k}
  except Exception as e:error=type(e).__name__+': '+str(e)
 after=rt.sha(rt.MODEL);ok=not error and final is not None and final['usedMiB']==0 and len(samples)>5 and margin>=1024 and wall<=300 and after==rt.MODEL_SHA
 r={'status':'CAPTURE_PASS' if ok else 'CAPTURE_BLOCKED','arm':arm,'error':error,'gpuSeconds':wall,'peakMiB':peak,'headroomMiB':margin,'final':final,'residency':res,'baseAfter':after,'files':{f.name:rt.sha(f) for f in out.iterdir() if f.is_file()},'evaluationLabelsRead':False}
 rt.save(out/'receipt.json',r);print(json.dumps(r),flush=True)
sys.exit(0 if ok else 1)
