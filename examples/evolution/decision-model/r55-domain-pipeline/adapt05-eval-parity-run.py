"""Execute only the historical 24-row technical parity fixture, never fresh evaluation."""
import pathlib,sys,json,os,signal,subprocess,time,re
import r54_native_2b as rt
h=pathlib.Path(__file__).resolve().parent
assert rt.sha(h/'scorer')=='f453f06e946fe78283cf3f2fad34210e92803fb7b7484bd70f529504a566eaee'
assert rt.sha(h/'parity/manifest.txt')=='7516ddd1d5a97afb8942053003f68316acdc200aec0fac6212cb49f87d158c0b'
assert rt.sha(h/'parity/render-meta.json')=='4d7b5c7e973fe0dbed02b91d8cbd703ef675c3708d1c49fd5f7d776c33851edf'
meta=json.loads((h/'parity/render-meta.json').read_bytes());man=(h/'parity/manifest.txt').read_text().splitlines()
assert len(meta)==24 and len(man)==48
for i,m in enumerate(meta):
 k,p=man[2*i:2*i+2];assert k==m['captureId'] and rt.sha(pathlib.Path(p))==m['promptSHA256']
a=rt.assets();out=h/'actual'
with rt.lease() as initial:
 out.mkdir(exist_ok=False);start=time.monotonic()
 def deadline(*_):raise TimeoutError('PARITY_WALL')
 signal.signal(signal.SIGALRM,deadline);signal.alarm(75)
 error=None;final=None;proc=None
 with (out/'gpu.csv').open('w') as f,(out/'native.log').open('wb') as log:
  mon=subprocess.Popen(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits','-lms','100'],stdout=f,stderr=subprocess.DEVNULL)
  try:
   env={k:v for k,v in os.environ.items() if not k.startswith('LLAMA_ARG_')};env.update(CUDA_VISIBLE_DEVICES='0',LD_LIBRARY_PATH=str(rt.SERVER.parent)+':'+str(rt.TOOLCHAIN/'lib')+':'+str(rt.TOOLCHAIN/'lib64'))
   proc=subprocess.Popen([str(h/'scorer'),str(rt.MODEL),str(h/'parity/manifest.txt'),str(out/'scores.tsv'),'-','0','24'],stdout=log,stderr=subprocess.STDOUT,env=env);assert proc.wait(timeout=65)==0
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
   assert 'SCORE_ROWS=24' in s and re.search(r'offloaded\s+43/43\s+layers to GPU',s)
   w=re.findall(r'(\S+)\s+model buffer size\s*=\s*([\d.]+)\s*MiB',s);assert w and all(n=='CUDA0' or float(v)==0 for n,v in w) and sum(float(v) for n,v in w if n=='CUDA0')*1048576>=rt.TENSOR_BYTES*.99
  except Exception as e:error=repr(e)
 after=rt.sha(rt.MODEL);ok=not error and final is not None and final['usedMiB']==0 and wall<=90 and peak<=initial['totalMiB']-1024 and after==rt.MODEL_SHA
 rec={'status':'PARITY_CAPTURE_PASS' if ok else 'PARITY_CAPTURE_BLOCKED','error':error,'scope':'HISTORICAL_TRAIN24_ONLY','freshEvaluationCalls':0,'gpuSeconds':wall,'peakMiB':peak,'initial':initial,'final':final,'baseAfter':after,'files':{f.name:rt.sha(f) for f in out.iterdir() if f.is_file()}}
 rt.save(out/'receipt.json',rec);print(json.dumps(rec),flush=True)
sys.exit(0 if ok else 1)
