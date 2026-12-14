"""Scoped successor admission following byte-exact historical runtime witness."""
import pathlib,json,os,subprocess,re,time,signal,sys
import r54_native_2b as rt
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
entry=read('adapt09-linkage-successor-protocol.json')
for n,z in entry['pins'].items():assert rt.sha(h/n)==z,n
a=read('adapt09-linkage-audit.json');w=read('adapt09-linkage-witness-receipt.json')
assert w['status']=='SCOPED_HISTORICAL_WITNESS_PASS' and w['historicalRows']==192 and all(w['byteExact'].values()) and w['resident'] and w['final']['usedMiB']==0
p=read('adapt09-tristate-protocol.json');assert p['arms']==['base'] and p['rows']==216 and not p['fitAuthorized']
for n,z in p['pins'].items():assert rt.sha(h/n)==z,n
assert not (h/'adapt09-tristate-reference.json').exists() and not (h/'adapt09-tristate-trusted-fixtures.json').exists()
pre=read('preflight.json')
for n,k in [('scorer','binarySHA256'),('render/manifest.txt','manifestSHA256'),('render/render-meta.json','renderMetaSHA256'),('r54_native_2b.py','runtimeHelperSHA256')]:assert rt.sha(h/n)==pre[k],n
meta=read('render/render-meta.json');man=(h/'render/manifest.txt').read_text().splitlines();src=read('adapt09-tristate-visible.json')['rows']
assert len(meta)==len(src)==216 and len(man)==432
for i,m in enumerate(meta):
 k,q=man[2*i:2*i+2];assert k==m['captureId'] and m['id']==src[i]['id'] and rt.sha(h/q)==m['promptSHA256']
env={k:v for k,v in os.environ.items() if not k.startswith('LLAMA_ARG_')}
env.update(CUDA_VISIBLE_DEVICES='0',LD_LIBRARY_PATH=str(rt.SERVER.parent)+':'+str(rt.TOOLCHAIN/'lib')+':'+str(rt.TOOLCHAIN/'lib64'))
def check():
 assert rt.sha(rt.MODEL)==a['modelSHA256'] and rt.sha(rt.SERVER)==a['serverSHA256'] and rt.sha(rt.R/'source.tar.gz')==a['sourceArchiveSHA256']
 assert rt.sha(rt.R/'linkage-01.json')==a['historicalLinkageSHA256']
 assert rt.sha(pathlib.Path('/lib64/ld-linux-x86-64.so.2'))==a['loaderSHA256']
 for exe,expected,e in [(rt.SERVER,a['serverActualLibraryHashes'],{**env,'LD_LIBRARY_PATH':str(rt.TOOLCHAIN/'lib')+':'+str(rt.TOOLCHAIN/'lib64')}),(h/'scorer',a['scorerActualLibraryHashes'],env)]:
  s=subprocess.check_output(['ldd',str(exe)],env=e,text=True,timeout=20)
  paths=set(re.findall(r'=>\s+(/\S+)\s+\(',s))
  assert paths==set(expected) and all(rt.sha(pathlib.Path(k))==v for k,v in expected.items()),'SUCCESSOR_LINKAGE_DRIFT'
 return {'modelSha256':rt.MODEL_SHA,'historicalLinkageReceiptSha256':rt.LINK_SHA,'successorAuditSHA256':entry['pins']['adapt09-linkage-audit.json'],'witnessReceiptSHA256':entry['pins']['adapt09-linkage-witness-receipt.json'],'successorProtocolSHA256':rt.sha(h/'adapt09-linkage-successor-protocol.json')}
out=h/'base';assert not out.exists()
assets=check()
with rt.lease() as initial:
 out.mkdir();start=time.monotonic();error=None;final=None;proc=None
 rt.save(out/'start.json',{'arm':'base','protocolSHA256':rt.sha(h/'adapt09-tristate-protocol.json'),'binarySHA256':rt.sha(h/'scorer'),'manifestSHA256':rt.sha(h/'render/manifest.txt'),'renderMetaSHA256':rt.sha(h/'render/render-meta.json'),'adapterSHA256':None,'scale':'0','assets':assets})
 def deadline(*_):raise TimeoutError('WALL_OR_SIGNAL')
 for sig in (signal.SIGALRM,signal.SIGTERM,signal.SIGINT,signal.SIGHUP):signal.signal(sig,deadline)
 signal.alarm(100)
 with (out/'gpu.csv').open('w') as f,(out/'native.log').open('wb') as log:
  mon=subprocess.Popen(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits','-lms','100'],stdout=f,stderr=subprocess.DEVNULL)
  try:
   proc=subprocess.Popen([str(h/'scorer'),str(rt.MODEL),str(h/'render/manifest.txt'),str(out/'features.bin'),str(out/'scores.tsv')],cwd=h,stdout=log,stderr=subprocess.STDOUT,env=env)
   assert proc.wait(timeout=95)==0
  except Exception as e:error=repr(e)
  finally:
   signal.alarm(0)
   if proc:rt.stop(proc)
   rt.stop(mon)
 try:final=rt.idle()
 except Exception as e:error=error or repr(e)
 wall=time.monotonic()-start
# GPU released before post-execution hash checks.
try:assert check()==assets
except Exception as e:error=error or repr(e)
peak=max([int(x) for x in (out/'gpu.csv').read_text().splitlines() if x.strip().isdigit()],default=0)
s=(out/'native.log').read_text(errors='replace')
wts=re.findall(r'(\S+)\s+model buffer size\s*=\s*([\d.]+)\s*MiB',s)
resident=bool(re.search(r'offloaded\s+43/43\s+layers to GPU',s) and wts and all(n=='CUDA0' or float(v)==0 for n,v in wts) and sum(float(v) for n,v in wts if n=='CUDA0')*1048576>=rt.TENSOR_BYTES*.99)
after=rt.sha(rt.MODEL)
ok=not error and 'SCORE_ROWS=216' in s and resident and final is not None and final['usedMiB']==0 and wall<=120 and peak<=initial['totalMiB']-1024 and after==rt.MODEL_SHA
rec={'status':'TRAIN_CAPTURE_PASS' if ok else 'TRAIN_CAPTURE_BLOCKED','arm':'base','error':error,'trainCaptureCalls':216 if ok else None,'gpuSeconds':wall,'peakMiB':peak,'initial':initial,'final':final,'baseAfter':after,'resident':resident,'successorAssets':assets,'files':{f.name:rt.sha(f) for f in out.iterdir() if f.is_file()}}
rt.save(out/'receipt.json',rec);print(json.dumps(rec),flush=True)
sys.exit(0 if ok else 1)
