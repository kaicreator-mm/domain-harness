"""No-fit reproduction through the reusable prepare and runner, using immutable M179 train/cal data."""
import json,pathlib,sys,os,shutil
import numpy as np,torch
from recipe_contract import sha,verify_panels,require
from recipe_prepare import prepare
from m173_common import messages
from hashlib import sha256
historical=pathlib.Path(sys.argv[1]);workspace=pathlib.Path(sys.argv[2]);model=pathlib.Path(sys.argv[3]);pin=json.loads(pathlib.Path(sys.argv[4]).read_text())
workspace.mkdir(exist_ok=False);inp=workspace/"input";inp.mkdir()
def check(p,rec):require(sha(p)==rec["sha256"],"HISTORICAL_ASSET")
check(historical/"native-base/receipt.json",pin["rawBaseReceipt"]);check(historical/"fit/fit.json",pin["fitReceipt"])
fit=json.loads((historical/"fit/fit.json").read_text());config={"mode":"REPLAY_ONLY","historicalReplay":True,"historicalReceiptSHA256":pin["rawBaseReceipt"]["sha256"],"captureSHA256":pin["captureSHA256"],"fields":{"actionIntent":["OBTAIN","VERIFY_FILE","RESOLVE_STATUS","ESCALATE"],"conditionState":["MISSING","SATISFIED","UNCERTAIN"]},"counts":{"train":12,"cal":6},"seed":179,"steps":2,"aStep":.025,"bStep":.15,"backtracking":[1,.5,.25],"pairSize":2,"splitPins":{}}
for split in ("train","cal"):
 orig=historical/"compiled"/(split+".json");check(orig,pin["compiledTrain" if split=="train" else "compiledCal"]);rows=json.loads(orig.read_text());data=[]
 for x in rows:
  require(x["execution"]["status"]=="OBSERVED" and x["execution"]["effects"]==0,"SOURCE")
  data.append({"id":x["id"],"split":split,"family":x["family"],"pair":x["id"].rsplit("-",1)[0],"sourceReceipt":sha256(json.dumps(x["execution"]["receipts"],sort_keys=True,separators=(",",":")).encode()).hexdigest(),"effects":0,"messages":messages(x),"target":x["target"]})
 path=inp/(split+".json");path.write_text(json.dumps(data,indent=2)+"\n");config["splitPins"][split]={"inputSHA256":sha(path),"families":sorted({x["family"] for x in data})}
cfg=workspace/"config.json";cfg.write_text(json.dumps(config,indent=2)+"\n");shutil.copyfile(historical/"fit-input/capture",inp/"capture")
counts={}
for split in ("train","cal"):
 prepare(str(model),str(inp/(split+".json")),str(inp),split,config)
 old=json.loads((historical/"fit-input"/(split+"-meta.json")).read_text());new=json.loads((inp/(split+"-meta.json")).read_text());require([{k:v for k,v in x.items() if k!="pair"} for x in new]==old,"META_REPRODUCTION")
 files=[f for f in (inp/(split+".txt")).read_text().splitlines() if f.endswith((".prompt",".full"))];unique={pathlib.Path(f).name for f in files}
 require(all((inp/f).read_bytes()==(historical/"fit-input"/f).read_bytes() for f in unique),"PROMPT_REPRODUCTION")
 counts[split]={"rows":len(new),"uniquePromptAndFullFiles":len(unique),"exact":True}
verify_panels(inp,config)
# Import the real reusable runner with its actual pinned model and captured train/cal; never enter its training main.
sys.argv=["recipe_runner.py",str(model),str(historical/"native-base"),str(workspace/"runner"),str(inp),str(cfg)]
import recipe_runner as rr
train=rr.readset(historical/"native-base/train","train");cal=rr.readset(historical/"native-base/cal","cal")
def metric_equal(a,b):
 return all(abs(a[k]-b[k])<=1e-7 for k in ("loss","margin","correct","joint","paired","goldCE"))
require(metric_equal(rr.metric(train),fit["baseTrain"]) and metric_equal(rr.metric(cal),fit["baseCal"]),"BASE_METRIC")
routes={}
for k,rec in pin["routes"].items():
 folder=historical/"fit"/k;native=historical/"fit"/(k+"-cal");check(folder/"factors.npz",rec["factors"]);check(folder/"adapter.gguf",rec["adapter"]);check(native/"receipt.json",rec["cal"])
 raw=json.loads((native/"receipt.json").read_text());require(raw["pass"] and raw["adapterSHA256"]==rec["adapter"]["sha256"],"NATIVE_ADAPTER")
 require(all(sha(native/f)==h for f,h in raw["rawHashes"].items()),"NATIVE_CAL_HASH")
 with np.load(folder/"factors.npz",allow_pickle=False) as f:A=torch.from_numpy(f["A"].copy());B=torch.from_numpy(f["B"].copy())
 actual=rr.readset(native/"raw","cal");require(metric_equal(rr.metric(actual),fit["routes"][k]["cal"]),"CAL_METRIC")
 pa=rr.parity(cal,actual,"internal" if k=="internal" else "head",A,B);require(pa["pass"],"NATIVE_PARITY")
 routes[k]={"metricExact":True,"parityPass":pa["pass"],"maxLogitError":pa["max"],"maxBranchScoreError":pa["branchScoreMax"],"branches":len(pa["rows"]),"adapterSHA256":rec["adapter"]["sha256"],"rawHashesVerified":len(raw["rawHashes"])}
 print("ROUTE="+json.dumps({"route":k,**routes[k]}),flush=True)
result={"schema":"dh-m180-reusable-engine-reproduction/v1","status":"PASS","historicalOnly":True,"prepared":counts,"baseMetricExact":True,"routes":routes,"newModelCalls":0,"newTrainingUpdates":0,"heldout":"NOT_READ","qualification":"NOT_QUALIFIED"}
(workspace/"reproduction.json").write_text(json.dumps(result,indent=2)+"\n");print("REPRODUCTION="+json.dumps(result),flush=True)
