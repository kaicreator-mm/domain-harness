set -euo pipefail
export R=kaicreator-mm/domain-harness H=452355b34a42cff318e6c3f948621ec9400d88fb D=$(mktemp -d /tmp/dh-m171-fit.XXXXXX)
trap 'rm -rf "$D"' EXIT
python3 - <<'PY'
import os,json,base64,hashlib,pathlib,subprocess
d=pathlib.Path(os.environ['D']);r=os.environ['R'];h=os.environ['H'];b='examples/evolution/decision-model/r53-modern-dm2/'
for name in ['m171-scope.json','m171-capture.cpp','m171_fit.py','m171_common.py','m154_runtime.py','m154_mc03.py','m158-attempt2-technical-receipt.json']:
 a=json.loads(subprocess.check_output(['gh','api',f'repos/{r}/contents/{b+name}?ref={h}']));raw=base64.b64decode(a['content']);assert hashlib.sha1(b'blob '+str(len(raw)).encode()+bytes([0])+raw).hexdigest()==a['sha'];(d/name).write_bytes(raw);print(name,a['sha'],hashlib.sha256(raw).hexdigest())
PY
tar -C "$D" -cf - . | ssh -o BatchMode=yes -o ConnectTimeout=12 -p 22022 cc@localhost 'set -euo pipefail
V="$HOME/.cache/domain-harness/v01110"; R="$V/m154-minicpm5-runtime"; S="$R/llama.cpp-e18d1b21505423004e48b85403e3c699407e97c1"; L="$R/build-sm70/bin"; M="$V/m153-minicpm5-q4/MiniCPM5-15B-A2.5B-Q4_K_M.gguf"; PY="$HOME/venvs/mt-pruning-cuda/bin/python"
P="$V/m171-fit"; mkdir -p "$P"; A=$(mktemp -d "$P/bundle.XXXXXX"); echo "ARTIFACT_DIR=$A"; tar -xf - -C "$A"; cd "$A"
export LD_LIBRARY_PATH="$L:$HOME/.cache/mt-pruning/r20-r1/conda/lib:$HOME/.cache/mt-pruning/r20-r1/conda/lib64"
export PYTHONPATH="$S/gguf-py" OPENBLAS_NUM_THREADS=4 OMP_NUM_THREADS=4 CUDA_VISIBLE_DEVICES=0
cp "$V/m171-data/bundle.3IreA7/compiled/train.json" m171-compiled-train.json
cp "$V/m171-data/bundle.3IreA7/compiled/cal.json" m171-compiled-cal.json
test "$(sha256sum m171-compiled-train.json | cut -d" " -f1)" = c83d7d0bdfe85cc85f2e8586762f5f9cf3b5cb8930a4c9882b9e2427334b057a
test "$(sha256sum m171-compiled-cal.json | cut -d" " -f1)" = b75a4dba0074b11d5465c98ee87651ee6ee5db0b6f22fee236db1085554769a2
test ! -e m171-compiled-dev.json; test ! -e m171-dev-reference.json
python3 -m py_compile m171_fit.py
g++ -std=c++17 -O2 -I"$S/include" -I"$S/ggml/include" m171-capture.cpp -L"$L" -Wl,-rpath,"$L" -lllama -lggml -lggml-base -o capture
sha256sum capture
mkdir rendered
"$PY" m171_fit.py render "$M" m171-compiled-train.json m171-compiled-cal.json "$A/rendered"
sha256sum rendered/render.json
python3 -c "import pathlib,m154_runtime as r; p=pathlib.Path.home()/\".cache/domain-harness/v01110\"; x=r.verified_assets(p/\"m153-minicpm5-q4/acquire-03.json\",p/\"m154-minicpm5-runtime/build-01.json\"); t=r.read(pathlib.Path(\"m158-attempt2-technical-receipt.json\")); assert all(t[k]==v for k,v in x.items()); print(\"ASSET_PINS=\"+str(x))"
test ! -e "$P/attempt-1"
export A P M PY
python3 - <<"PYRUN"
import os,subprocess,pathlib,time,json,signal
import m154_runtime as rt
p=pathlib.Path(os.environ["P"]); a=pathlib.Path(os.environ["A"]); m=os.environ["M"]; py=os.environ["PY"]; out=p/"attempt-1"
with rt.lease() as initial:
 out.mkdir(exist_ok=False);start=time.monotonic();rt.atomic(out/"start.json",{"attempt":1,"initial":initial})
 def deadline(*a):raise TimeoutError("M171_GPU_WALL_BUDGET")
 old=signal.signal(signal.SIGALRM,deadline);signal.alarm(240);error=None;monitor=None;child=None
 with (out/"gpu.csv").open("w") as gpu:
  try:
   monitor=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=gpu,stderr=subprocess.DEVNULL)
   def run(cmd,log):
    global child
    with log.open("wb") as f:
     child=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT)
     try:
      code=child.wait();assert code==0,(log.name,code)
     finally:
      rt.stop(child);child=None
   run([str(a/"capture"),m,str(a/"rendered/manifest.txt"),str(out/"base.bin"),str(out/"base.tsv")],out/"base.log")
   base=rt.analyze_log((out/"base.log").read_text(errors="replace"));assert rt.memory()["usedMiB"]<100
   run([py,str(a/"m171_fit.py"),"fit",str(out/"base"),str(a/"rendered/render.json"),str(out)],out/"fit.log")
   run([str(a/"capture"),m,str(a/"rendered/manifest.txt"),str(out/"reload.bin"),str(out/"reload.tsv"),str(out/"adapter.gguf")],out/"reload.log")
   reload=rt.analyze_log((out/"reload.log").read_text(errors="replace"))
   run([py,str(a/"m171_fit.py"),"check",str(out/"base"),str(out/"reload"),str(a/"rendered/render.json"),str(out)],out/"check.log")
  except Exception as e:error=type(e).__name__+": "+str(e)
  finally:
   signal.alarm(0);signal.signal(signal.SIGALRM,old)
   if child is not None:rt.stop(child)
   if monitor is not None:rt.stop(monitor)
 samples=[int(x.strip()) for x in (out/"gpu.csv").read_text().splitlines() if x.strip().isdigit()];peak=max(samples,default=initial["usedMiB"]);margin=rt.headroom(initial,peak);wall=time.monotonic()-start;clean=rt.memory()["usedMiB"]<100
 result={"schema":"dh-m171-fit-run/v1","status":"DOMAIN_FIT_TECH_PASS" if not error and clean and margin>=1024 and wall<=240 else "FIT_NOT_PASS","attempt":1,"wallSeconds":wall,"initial":initial,"peakMiB":peak,"headroomMiB":margin,"gpuSamples":len(samples),"cleanUnload":clean,"error":error,"artifactSha256":{x.name:rt.file_sha(x) for x in out.iterdir() if x.is_file()},"baseResidency":locals().get("base"),"reloadResidency":locals().get("reload"),"fit":rt.read(out/"fit.json") if (out/"fit.json").exists() else None,"reload":rt.read(out/"reload.json") if (out/"reload.json").exists() else None}
 rt.atomic(out/"receipt.json",result);print("FIT_RECEIPT="+json.dumps(result),flush=True)
 for n in ("base.log","fit.log","reload.log","check.log"):
  q=out/n
  if q.exists():print(n+" TAIL="+q.read_text(errors="replace")[-1600:],flush=True)
 print("BASE_SHA_AFTER="+rt.file_sha(pathlib.Path(m)),flush=True)
 raise SystemExit(0 if result["status"]=="DOMAIN_FIT_TECH_PASS" else 1)
PYRUN
'
