"""M157 actual pre-dispatch bundle identity check. Does not load a model or dispatch work."""
import argparse,hashlib,json,pathlib,subprocess
PINS={"execution":"6788499b6a0734d1a1ed842d427d8b5163af384217fa3f661ce3e341911d7bd7","evaluation":"c2cb2b1d07aca0ff07dfe4a08cddffe16a7656a931b7628539f5b7fb0f5daeb3","sdk":"0cb41fa59a34aa6875739356d344d4a93e1e93d8be8eee610d8d344d552771ed"}
HEAD="57b7310fa35c36a6460ec26be7dd6df9be5c9a15"
NODE="177208bfc4a9403121a40c72d038c670f4fd937fa16ca7df0a720e90be0fe2d9"
def sha(p):
 h=hashlib.sha256()
 with p.open("rb") as f:
  for x in iter(lambda:f.read(4194304),b""):h.update(x)
 return h.hexdigest()
def require(x,msg):
 if not x:raise ValueError(msg)
def verify(a,node):
 counts={}
 for role,count in (("execution",15),("evaluation",6)):
  b=a/role;mp=b/"manifest.json"
  require(sha(mp)==PINS[role],"MANIFEST_PIN:"+role)
  m=json.loads(mp.read_bytes());require(m["sourceHead"]==HEAD and m["role"]==role and len(m["files"])==count,"MANIFEST_ROLE")
  for x in m["files"]:
   f=b/x["path"];require(f.is_file() and sha(f)==x["sha256"] and f.stat().st_size==x["bytes"],"FILE_DRIFT:"+x["path"])
  counts[role]=count
 # Reference absence is a staged file-set property, not OS security isolation.
 require(not list((a/"execution/examples").rglob("*references*")) and not list((a/"execution/examples").rglob("*d0-actual-rows*")),"REFERENCE_LEAK")
 sdk=(a/"execution/node_modules/@kaicreator/domain-harness").resolve();sm=a/"sdk-manifest.json"
 require(sha(sm)==PINS["sdk"],"SDK_MANIFEST")
 entries=json.loads(sm.read_bytes());require(len(entries)==99,"SDK_COUNT")
 for x in entries:require(sha(sdk/x["path"])==x["sha256"],"SDK_DRIFT:"+x["path"])
 require(sha(node)==NODE,"NODE_PIN")
 require(subprocess.check_output([str(node),"--version"],text=True).strip()=="v22.12.0","NODE_VERSION")
 return {"schema":"dh-m157-pre-dispatch-bundle/v1","status":"ACTUAL_BUNDLE_IDENTITY_PASS_NOT_MODEL_VALIDATION","sourceHead":HEAD,"fileCounts":counts,"sdkFiles":len(entries),"nodeVersion":"v22.12.0","manifestPins":PINS,"newModelCalls":0,"newToolCalls":0,"gpuInference":"NOT_RUN","heldout":"NOT_READ"}
if __name__=="__main__":
 p=argparse.ArgumentParser();p.add_argument("--bundle",type=pathlib.Path,required=True);p.add_argument("--node",type=pathlib.Path,required=True);p.add_argument("--out",type=pathlib.Path,required=True);a=p.parse_args()
 rec=verify(a.bundle,a.node);require(not a.out.exists(),"OUTPUT_EXISTS");a.out.write_text(json.dumps(rec,indent=2)+"\n");print(json.dumps(rec));print("receiptSha256",sha(a.out))
