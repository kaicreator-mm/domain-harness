import json,sys,pathlib
actual,dev,ret,out=map(pathlib.Path,sys.argv[1:5]);rows=json.loads(actual.read_text());dr={x["id"]:x["target"] for x in json.loads(dev.read_text())};rr={x["id"]:x["answer"] for x in json.loads(ret.read_text())};assert len(dr)==12 and len(rr)==4
res={}
for route in sorted({x["route"] for x in rows}):
 r=[x for x in rows if x["route"]==route];assert len(r)==16 and {x["id"] for x in r}==set(dr)|set(rr)
 details=[]
 for x in r:
  d=x.get("draft",{});i=x["id"]
  if i in dr:
   c=d.get("conditionState")==dr[i]["conditionState"];a=d.get("actionIntent")==dr[i]["actionIntent"];details.append({"id":i,"condition":c,"action":a,"joint":c and a,"expected":dr[i],"actual":d,"status":x["status"]})
  else:details.append({"id":i,"retention":str(d.get("answer","")).strip().casefold()==rr[i],"expected":rr[i],"actual":d})
 domain=[x for x in details if "joint" in x];g={}
 for x in domain:g.setdefault(x["id"].rsplit("-",1)[0],[]).append(x["joint"])
 assert len(g)==6 and all(len(v)==2 for v in g.values())
 res[route]={"condition":sum(x["condition"] for x in domain),"action":sum(x["action"] for x in domain),"joint":sum(x["joint"] for x in domain),"paired":sum(all(v) for v in g.values()),"retention":sum(x.get("retention",False) for x in details),"details":details}
v={"schema":"dh-m179-structured-score/v1","domainCount":12,"retentionCount":4,"routes":res,"limits":"Same-author synthetic references, two dev families, narrow retention. No qualification."};out.write_text(json.dumps(v,indent=2)+"\n");print("STRUCTURED_SCORE="+json.dumps(v),flush=True)
