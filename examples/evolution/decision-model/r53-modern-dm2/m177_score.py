import json,sys,pathlib
actual,ref,out=map(pathlib.Path,sys.argv[1:4]);a=json.loads(actual.read_text());ref=json.loads(ref.read_text());r={x["id"]:x["target"] for x in ref};assert len(r)==12
res={}
for kind,rows in a["routes"].items():
 assert len(rows)==24 and len({x["id"] for x in rows})==24
 pairs={i:{} for i in r}
 for x in rows:
  i=x["row"];field=x["field"];assert i in pairs and field not in pairs[i]
  gold=r[i]["conditionState" if field=="condition" else "actionIntent"];j=x["choices"].index(gold);s=x["scores"]
  pairs[i][field]={"actual":x["choice"],"expected":gold,"correct":x["choice"]==gold,"margin":s[j]-max(v for k,v in enumerate(s) if k!=j)}
 detail=[]
 for i,p in pairs.items():
  assert set(p)=={"condition","action"};detail.append({"id":i,**p,"joint":p["condition"]["correct"] and p["action"]["correct"]})
 groups={}
 for x in detail:groups.setdefault(x["id"].rsplit("-",1)[0],[]).append(x)
 assert len(groups)==6 and all(len(v)==2 for v in groups.values())
 res[kind]={"condition":sum(x["condition"]["correct"] for x in detail),"action":sum(x["action"]["correct"] for x in detail),"joint":sum(x["joint"] for x in detail),"paired":sum(all(x["joint"] for x in v) for v in groups.values()),"meanMargin":sum(x[k]["margin"] for x in detail for k in ("condition","action"))/24,"details":detail}
v={"schema":"dh-m177-candidate-score/v1","count":12,"routes":res,"limits":"Actual native first-token candidate ranking, not unconstrained generation. Same-author synthetic labels, two dev families. No general retention test, no qualification."}
out.write_text(json.dumps(v,indent=2)+"\n");print("SCORE="+json.dumps(v),flush=True)
