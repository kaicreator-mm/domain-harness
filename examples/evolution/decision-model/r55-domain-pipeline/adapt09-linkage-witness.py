"""Bounded historical runtime witness; original dependency receipt remains immutable."""
import pathlib,json,hashlib,subprocess,os,re,time
import r54_native_2b as rt
h=pathlib.Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
p=read(h/'adapt09-linkage-witness-protocol.json')
assert rt.sha(h/'adapt09-linkage-audit.json')==p['auditSHA256']
assert rt.sha(h/'adapt09-linkage-witness.py')==p['runnerSHA256']
a=read(h/'adapt09-linkage-audit.json')
old=rt.V/'r55-adapt08-shared-01'
assert rt.sha(rt.MODEL)==a['modelSHA256'] and rt.sha(rt.SERVER)==a['serverSHA256'] and rt.sha(rt.R/'source.tar.gz')==a['sourceArchiveSHA256']
assert rt.sha(rt.R/'linkage-01.json')==a['historicalLinkageSHA256']
assert rt.sha(pathlib.Path('/lib64/ld-linux-x86-64.so.2'))==a['loaderSHA256']
for k,z in p['historicalPins'].items():assert rt.sha(old/k)==z,k
env={k:v for k,v in os.environ.items() if not k.startswith('LLAMA_ARG_')}
env.update(CUDA_VISIBLE_DEVICES='0',LD_LIBRARY_PATH=str(rt.SERVER.parent)+':'+str(rt.TOOLCHAIN/'lib')+':'+str(rt.TOOLCHAIN/'lib64'))
def check(exe,expected,e):
 s=subprocess.check_output(['ldd',str(exe)],env=e,text=True,timeout=20)
 paths=set(re.findall(r'=>\s+(/\S+)\s+\(',s))
 assert paths==set(expected) and all(rt.sha(pathlib.Path(k))==v for k,v in expected.items())
check(rt.SERVER,a['serverActualLibraryHashes'],{**env,'LD_LIBRARY_PATH':str(rt.TOOLCHAIN/'lib')+':'+str(rt.TOOLCHAIN/'lib64')})
check(old/'scorer',a['scorerActualLibraryHashes'],env)
meta=read(old/'render/render-meta.json');lines=(old/'render/manifest.txt').read_text().splitlines()
assert len(meta)==192 and len(lines)==384
for i,m in enumerate(meta):
 k,q=lines[2*i:2*i+2];assert k==m['captureId'] and rt.sha(old/q)==m['promptSHA256']
out=h/'actual';assert not out.exists()
with rt.lease() as initial:
 out.mkdir();start=time.monotonic();error=None
 with (out/'gpu.csv').open('w') as g,(out/'native.log').open('wb') as log:
  mon=subprocess.Popen(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits','-lms','100'],stdout=g,stderr=subprocess.DEVNULL)
  proc=None
  try:
   proc=subprocess.Popen([str(old/'scorer'),str(rt.MODEL),str(old/'render/manifest.txt'),str(out/'features.bin'),str(out/'scores.tsv')],cwd=old,env=env,stdout=log,stderr=subprocess.STDOUT)
   assert proc.wait(timeout=95)==0
  except Exception as e:error=repr(e)
  finally:
   if proc:rt.stop(proc)
   rt.stop(mon)
 final=rt.idle();wall=time.monotonic()-start
peak=max([int(x) for x in (out/'gpu.csv').read_text().splitlines() if x.strip().isdigit()],default=0)
s=(out/'native.log').read_text(errors='replace')
weights=re.findall(r'(\S+)\s+model buffer size\s*=\s*([\d.]+)\s*MiB',s)
resident=bool(re.search(r'offloaded\s+43/43\s+layers to GPU',s) and weights and all(k=='CUDA0' or float(v)==0 for k,v in weights) and sum(float(v) for k,v in weights if k=='CUDA0')*1048576>=rt.TENSOR_BYTES*.99)
same={k:(out/k).exists() and rt.sha(out/k)==rt.sha(old/'base'/k) for k in ('features.bin','scores.tsv')}
ok=not error and 'SCORE_ROWS=192' in s and resident and all(same.values()) and final['usedMiB']==0 and wall<=120 and peak<=initial['totalMiB']-1024 and rt.sha(rt.MODEL)==rt.MODEL_SHA
o={'status':'SCOPED_HISTORICAL_WITNESS_PASS' if ok else 'SCOPED_HISTORICAL_WITNESS_HOLD','error':error,'protocolSHA256':rt.sha(h/'adapt09-linkage-witness-protocol.json'),'historicalRows':192,'byteExact':same,'resident':resident,'wallSeconds':wall,'peakMiB':peak,'initial':initial,'final':final,'files':{f.name:rt.sha(f) for f in out.iterdir() if f.is_file()},'limits':'Historical exact replay only, no new semantic qualification or automatic activation of successor dependency pin.'}
rt.save(out/'receipt.json',o);print(json.dumps(o),flush=True)
raise SystemExit(0 if ok else 1)
