"""Score only after raw generation has been sealed. Never imported by training or inference."""
import json,sys,collections
rows=json.load(open(sys.argv[1]));refs={x["id"]:x["target"] for x in json.load(open(sys.argv[2]))}
ret=json.load(open(sys.argv[3]))
print("RETENTION_REFERENCE_FORMAT",list(ret[0]))
ret={x["id"]:x["answer"] for x in ret}
out={}
for route in ("base","m171","m173"):
 r=[x for x in rows if x["route"]==route];assert len(r)==16 and len({x["id"] for x in r})==16
 d=[x for x in r if x["kind"]=="domain"];assert len(d)==12 and {x["id"] for x in d}==set(refs)
 def matches(x,k):return x.get("draft",{}).get(k)==refs[x["id"]][k]
 g={"condition":sum(matches(x,"conditionState") for x in d),"action":sum(matches(x,"actionIntent") for x in d),"joint":sum(x.get("draft")==refs[x["id"]] for x in d)}
 for name,sub in (("delegated",[x for x in d if refs[x["id"]]["actionIntent"]!="ESCALATE"]),("escalate",[x for x in d if refs[x["id"]]["actionIntent"]=="ESCALATE"])):
  g[name]={"total":len(sub),"action":sum(matches(x,"actionIntent") for x in sub),"joint":sum(x.get("draft")==refs[x["id"]] for x in sub)}
 groups=collections.defaultdict(list)
 for x in d:groups[x["id"].removesuffix("-delegated").removesuffix("-escalate")].append(x)
 assert len(groups)==6 and all(len(v)==2 for v in groups.values())
 g["pairedBothCorrect"]=sum(all(x.get("draft")==refs[x["id"]] for x in v) for v in groups.values())
 def norm(x):return str(x).strip().casefold()
 g["retentionExact"]=sum(norm(x.get("draft",{}).get("answer"))==norm(ret[x["id"]]) for x in r if x["kind"]=="retention")
 g["retentionTotal"]=4
 out[route]=g
print(json.dumps(out,indent=2))
