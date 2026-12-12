"""Replay actual M179 native captured logits; no GPU, fitting or dev reads."""
import pathlib,json,sys,torch,numpy as np
from semantic_recipe import selection,branch_scores
torch.set_num_threads(4)
root=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2]);fit=json.loads((root/"fit/fit.json").read_text());expected=json.loads((root/"fit/spans.json").read_text());res={}
for name,split,raw,reference in [("base-train","train",root/"native-base/train",fit["baseTrain"]),("base-cal","cal",root/"native-base/cal",fit["baseCal"]),*[(k+"-cal","cal",root/"fit"/(k+"-cal")/"raw",fit["routes"][k]["cal"]) for k in ("head-ce","head","internal")]]:
 meta=json.loads((root/"fit-input"/(split+"-meta.json")).read_text());expectedRows={x["id"]:x for x in expected[split]};ref={x["id"]:x for x in reference["rows"]};maxdiff=0.;spans=positions=0
 for m in meta:
  targets={b["id"]:np.fromfile(raw/b["id"]/"target.i32",np.int32).tolist() for b in m["branches"]};groups,layout=selection(m,targets);ls={};bs=[]
  for b,e in zip(m["branches"],expectedRows[m["id"]]["branches"]):
   id=b["id"];s=layout[id];assert id==e["id"] and targets[id]==e["originalTarget"] and s["spans"]==e["spans"] and s["n"]==e["n"] and s["fullN"]==e["fullN"],id
   l=np.fromfile(raw/id/"logits.f32",np.float32).reshape(-1,130560);assert len(l)==len(targets[id]);ls[id]=torch.from_numpy(l[s["keep"]].copy());bs.append({**b,"spans":s["spans"],"target":torch.tensor([targets[id][i] for i in s["keep"]])});spans+=1;positions+=s["n"]
  scores=branch_scores({"branches":bs,"groups":groups},ls)
  for field,v in scores.items():maxdiff=max(maxdiff,float((v-torch.tensor(ref[m["id"]]["fields"][field]["scores"])).abs().max()))
 assert maxdiff<=1e-6,(name,maxdiff)
 res[name]={"rows":len(meta),"branches":spans,"selectedPositions":positions,"maxScoreError":maxdiff}
print(json.dumps(res),flush=True);out.write_text(json.dumps({"schema":"dh-m180-actual-recipe-replay/v1","panels":res,"newModelCalls":0,"newTrainingUpdates":0,"heldout":"NOT_READ"},indent=2)+"\n")
