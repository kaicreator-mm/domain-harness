"""M177 actual restricted candidate scores; no free-form generation and no reference in inference."""
import json,pathlib,sys,numpy as np
meta,fit,out=map(pathlib.Path,sys.argv[1:4]);routes=sys.argv[4:]
m=json.loads(meta.read_text());f=json.loads(fit.read_text());ids=f["tokenIDs"]
assert len(m)==24 and all("label" not in x for x in m) and ids==[54,55,56,57]
result={"schema":"dh-m177-native-candidate-eval/v1","routes":{},"heldout":"NOT_READ"}
for route in routes:
 root=out/route/"raw";r=[]
 for x in m:
  d=root/x["id"];t=np.fromfile(d/"target.i32",np.int32);l=np.fromfile(d/"logits.f32",np.float32).reshape(-1,130560)
  assert len(t)==len(l)==2 and t[0]==ids[0]
  s=l[0,ids[:len(x["choices"])]]
  r.append({**x,"scores":[float(z) for z in s],"choice":x["choices"][int(s.argmax())]})
 result["routes"][route]=r
(out/"actual.json").write_text(json.dumps(result,indent=2)+"\n")
print("ACTUAL_ROUTES="+json.dumps({k:len(v) for k,v in result["routes"].items()}),flush=True)
