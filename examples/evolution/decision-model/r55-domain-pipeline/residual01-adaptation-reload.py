import pathlib,sys,json,csv,subprocess,time,signal,re
import numpy as np
V=pathlib.Path.home()/".cache/domain-harness/v01110"
P=V/"r55-adapt04-capture-01"
F=V/"r55-adapt04-fit-02"
B=V/"r54-g12-a04-a05/bundle-01"
H=V/"r55-adapt04-vocab-only-01"
C=H/"capture-adapt04"
O=pathlib.Path(sys.argv[1])
sys.path.insert(0,str(B))
import r54_native_gemma_bos as rt
import r54_gemma_a04_a05 as cap
def req(x,m):
 if not x: raise RuntimeError(m)
def rms(x):return float(np.sqrt(np.mean(x.astype(np.float64)**2)))
def ce(z,y):
 a=z.astype(np.float64)-z.max(1,keepdims=True);return float(np.mean(np.log(np.exp(a).sum(1))-a[np.arange(len(y)),y]))
req(rt.sha(F/"fit.json")==sys.argv[2],"FIT_PIN")
f=json.loads((F/"fit.json").read_bytes());req(f["status"]=="CPU_FIT_PASS_NATIVE_PENDING","FIT_STATUS")
for k,h in f["files"].items():req(rt.sha(F/k)==h,"FIT_ASSET "+k)
req(rt.sha(P/"receipt.json")==f["sourcePanelReceiptSHA256"],"PANEL_PIN")
p=json.loads((P/"receipt.json").read_bytes())
req(rt.sha(P/"receipt.json")=="ff3d218ac42617469f40e14b18d66f3ea39344c347de2a2220a21ac7b4d8a8b5" and all(rt.sha(P/k)==h for k,h in p["files"].items()),"PANEL_FILES")
req(rt.sha(C)=="1a67c5f96d034fe424feb896ec43f0969be4b61b798bef17c4f88afb98ed3d53","CAPTURE_PIN")
req(rt.sha(H/"pilot-capture-manifest.txt")=="ad20390b1ed8b46b4a264f7fe876216e51707c8b103d5e6b6718e068e152536c","MANIFEST_PIN")
for i,r in enumerate(json.loads((H/"pilot-capture-bindings.json").read_bytes())):
 k,a,b=(H/"pilot-capture-manifest.txt").read_text().splitlines()[i*3:i*3+3];req(k==r["captureId"] and rt.sha(pathlib.Path(a))==r["promptSHA256"] and rt.sha(pathlib.Path(b))==r["fullSHA256"],"INPUT_PIN")
pins=rt.assets()
base=np.fromfile(P/"capture.bin",dtype="<f4").reshape(158,3840+262144)
internal=np.fromfile(P/"internal.bin",dtype="<f4").reshape(158,26880)
pred=np.load(F/"prediction.npz")
rows=list(csv.DictReader((P/"capture.tsv").open(),delimiter="\t"))
y=np.array([int(r["target"]) for r in rows]);tr=np.array([i for i,r in enumerate(rows) if r["row"].startswith("T")]);cal=np.array([i for i,r in enumerate(rows) if r["row"].startswith("C")])
req(len(tr)==158 and len(cal)==0,"ROWS")
def run(tag,scale):
 d=O/tag;d.mkdir()
 cmd=[str(C),str(rt.MODEL),str(H/"pilot-capture-manifest.txt"),str(d/"capture.bin"),str(d/"capture.tsv"),str(d/"tokens.tsv"),str(F/"adapter.gguf"),str(scale),str(d/"internal.bin")]
 with (d/"capture.log").open("wb") as log:
  q=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=cap.env())
  try:req(q.wait(timeout=75)==0,"CAPTURE_EXIT "+tag)
  finally:rt.stop(q)
 rt.idle()
 for n in ["capture.tsv","tokens.tsv"]:req((d/n).read_bytes()==(P/n).read_bytes(),"TOKEN_PARITY "+n)
 s=(d/"capture.log").read_text(errors="replace")
 req(re.search(r"offloaded\s+49/49\s+layers to GPU",s),"LAYERS")
 def buf(k):return [(n,float(v)) for n,v in re.findall(r"(\S+)\s+"+k+r" buffer size\s*=\s*([\d.]+)\s*MiB",s)]
 w,k=buf("model"),buf("KV")
 req(w and all(n=="CUDA0" or v==0 for n,v in w) and sum(v for n,v in w if n=="CUDA0")*1048576>=rt.TENSOR_BYTES*.99,"WEIGHTS")
 req(k and all(n=="CUDA0" or v==0 for n,v in k) and any(n=="CUDA0" and v>0 for n,v in k),"KV")
 req(set(re.findall(r"llama_context:\s*n_ctx\s*=\s*(\d+)",s))=={"1024"},"CONTEXT")
 a=np.fromfile(d/"capture.bin",dtype="<f4").reshape(base.shape);b=np.fromfile(d/"internal.bin",dtype="<f4").reshape(internal.shape)
 req(np.isfinite(a).all() and np.isfinite(b).all(),"FINITE")
 return a,b
res={};err=None
with rt.lease() as initial:
 O.mkdir(parents=True,exist_ok=False)
 t=time.monotonic()
 def deadline(*_):raise TimeoutError("GPU_WALL")
 signal.signal(signal.SIGALRM,deadline);signal.alarm(180)
 with (O/"gpu.csv").open("w") as log:
  mon=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=log,stderr=subprocess.DEVNULL)
  try:
   z,zi=run("zero",0)
   res["zeroExact"]=bool(np.array_equal(z,base) and np.array_equal(zi,internal))
   req(res["zeroExact"],"ZERO_PARITY")
   a,b=run("fitted",1)
   res["frozenGEGLUExact"]=bool(np.array_equal(b[:,:15360],internal[:,:15360]))
   res["frozenAttentionExact"]=bool(np.array_equal(b[:,19200:23040],internal[:,19200:23040]))
   actual=a[:,3840:]-base[:,3840:]; expected=pred["logits"]-base[:,3840:]
   res.update(actualDeltaRMS=rms(actual),relativeRMS=rms(actual-expected)/max(rms(expected),1e-30),cosine=float(np.sum(actual.astype(np.float64)*expected)/(np.linalg.norm(actual.astype(np.float64))*np.linalg.norm(expected.astype(np.float64)))),ffnPredictionRMS=rms(b[:,15360:19200]-pred["ffn"]),layerPredictionRMS=rms(b[:,23040:]-pred["layer"]),trainCE=[ce(base[tr,3840:],y[tr]),ce(a[tr,3840:],y[tr])])
   req(res["frozenGEGLUExact"] and res["frozenAttentionExact"],"FROZEN_BOUNDARY")
   req(res["actualDeltaRMS"]>=.001 and res["relativeRMS"]<=.25 and res["cosine"]>=.95 and res["trainCE"][1]<res["trainCE"][0],"NATIVE_GATES")
  except Exception as e:err=type(e).__name__+": "+str(e)
  finally:signal.alarm(0);rt.stop(mon)
 wall=time.monotonic()-t
 ss=[int(s) for s in (O/"gpu.csv").read_text().splitlines() if s.strip().isdigit()]
 peak=max(ss,default=initial["usedMiB"]);margin=min(initial["totalMiB"]-peak,initial["freeMiB"]-max(0,peak-initial["usedMiB"]))
 try:final=rt.idle()
 except Exception as e:final=None;err=err or str(e)
ok=not err and margin>=1024 and wall<=180 and final is not None and len(ss)>5
rec=dict(status="TECH_PASS_SCOPED" if ok else "BLOCKED_ATTEMPT_REVIEW",error=err,metrics=res,initial=initial,final=final,peakMiB=peak,headroomMiB=margin,gpuWallSeconds=wall,samples=len(ss),pins=pins,baseUnchanged=rt.sha(rt.MODEL)==rt.MODEL_SHA,fitReceiptSHA256=rt.sha(F/"fit.json"),adapterSHA256=rt.sha(F/"adapter.gguf"),predictionSHA256=rt.sha(F/"prediction.npz"),sourceSHA256=rt.sha(pathlib.Path(__file__)),files={str(x.relative_to(O)):rt.sha(x) for x in O.rglob("*") if x.is_file()},business="NOT_RUN",heldout="NOT_READ",qualification="NOT_QUALIFIED",evaluationLabelsRead=False,scope="ADAPT04_TRAIN_NATIVE_RELOAD_ONLY")
if not rec["baseUnchanged"]:rec["status"]="BLOCKED_ATTEMPT_REVIEW"
rt.save(O/"receipt.json",rec);print(json.dumps(rec),flush=True)
sys.exit(0 if rec["status"]=="TECH_PASS_SCOPED" else 1)
