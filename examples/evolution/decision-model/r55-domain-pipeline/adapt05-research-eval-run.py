"""One native load per arm. Authorized non-strict-blind research evaluation; no reference labels on execution host."""
import pathlib,sys,json,os,signal,subprocess,time,re
import r54_native_2b as rt
h=pathlib.Path(__file__).resolve().parent;p=json.loads((h/'adapt05-research-eval-protocol.json').read_bytes())
assert p['scope']=='NONSTRICT_BLIND_RESEARCH_ONLY' and p['freshEvaluationAuthorized'] is True and not p['fitAuthorized']
for n,v in p['pins'].items():assert rt.sha(h/n)==v,n
arm=sys.argv[1];assert arm in p['arms']
out=h/arm;adapter='-';scale='0'
if arm!='base':
 adapter=str(h.parent/'r55-adapt05-native-fit-01'/arm/'adapter.gguf');scale='1';assert rt.sha(pathlib.Path(adapter))==p['adapters'][arm]
meta=json.loads((h/'render/render-meta.json').read_bytes());man=(h/'render/manifest.txt').read_text().splitlines()
assert len(meta)==1850 and len(man)==3700
source=json.loads((h/'adapt05-eval-atomic-visible.json').read_bytes());assert len(source['rows'])==1850 and source['referenceAccess']=='NONE'
for i,m in enumerate(meta):
 k,q=man[2*i:2*i+2];assert k==m['captureId'] and m['id']==source['rows'][i]['id'] and rt.sha(pathlib.Path(q))==m['promptSHA256']
assert rt.sha(h/'scorer')==p['binarySHA256']
a=rt.assets()
with rt.lease() as initial:
 out.mkdir(exist_ok=False);start=time.monotonic();error=None;final=None;proc=None
 rt.save(out/'start.json',{'arm':arm,'protocolSHA256':rt.sha(h/'adapt05-research-eval-protocol.json'),'binarySHA256':rt.sha(h/'scorer'),'manifestSHA256':rt.sha(h/'render/manifest.txt'),'renderMetaSHA256':rt.sha(h/'render/render-meta.json'),'adapterSHA256':None if adapter=='-' else rt.sha(pathlib.Path(adapter)),'scale':scale,'assets':a})
 def deadline(*_):raise TimeoutError('WALL_OR_SIGNAL')
 for s in (signal.SIGALRM,signal.SIGTERM,signal.SIGINT,signal.SIGHUP):signal.signal(s,deadline)
 signal.alarm(285)
 with (out/'gpu.csv').open('w') as f,(out/'native.log').open('wb') as log:
  mon=subprocess.Popen(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits','-lms','100'],stdout=f,stderr=subprocess.DEVNULL)
  try:
   env={k:v for k,v in os.environ.items() if not k.startswith('LLAMA_ARG_')};env.update(CUDA_VISIBLE_DEVICES='0',LD_LIBRARY_PATH=str(rt.SERVER.parent)+':'+str(rt.TOOLCHAIN/'lib')+':'+str(rt.TOOLCHAIN/'lib64'))
   proc=subprocess.Popen([str(h/'scorer'),str(rt.MODEL),str(h/'render/manifest.txt'),str(out/'scores.tsv'),adapter,scale,'1850'],stdout=log,stderr=subprocess.STDOUT,env=env);assert proc.wait(timeout=275)==0
  except Exception as e:error=repr(e)
  finally:
   signal.alarm(0)
   if proc:rt.stop(proc)
   rt.stop(mon)
 try:final=rt.idle()
 except Exception as e:error=error or repr(e)
 wall=time.monotonic()-start;peak=max([int(x) for x in (out/'gpu.csv').read_text().splitlines() if x.strip().isdigit()],default=initial['usedMiB'])
 s=(out/'native.log').read_text(errors='replace')
 if not error:
  try:
   assert 'SCORE_ROWS=1850' in s and re.search(r'offloaded\s+43/43\s+layers to GPU',s)
   w=re.findall(r'(\S+)\s+model buffer size\s*=\s*([\d.]+)\s*MiB',s);assert w and all(n=='CUDA0' or float(v)==0 for n,v in w) and sum(float(v) for n,v in w if n=='CUDA0')*1048576>=rt.TENSOR_BYTES*.99
  except Exception as e:error=repr(e)
 after=rt.sha(rt.MODEL);ok=not error and final is not None and final['usedMiB']==0 and wall<=300 and peak<=initial['totalMiB']-1024 and after==rt.MODEL_SHA
 if adapter!='-':ok=ok and rt.sha(pathlib.Path(adapter))==p['adapters'][arm]
 rec={'status':'RESEARCH_EVAL_PASS' if ok else 'RESEARCH_EVAL_BLOCKED','arm':arm,'error':error,'freshEvaluationCalls':1850 if ok else None,'gpuSeconds':wall,'peakMiB':peak,'initial':initial,'final':final,'baseAfter':after,'files':{f.name:rt.sha(f) for f in out.iterdir() if f.is_file()}}
 rt.save(out/'receipt.json',rec);print(json.dumps(rec),flush=True)
sys.exit(0 if ok else 1)
