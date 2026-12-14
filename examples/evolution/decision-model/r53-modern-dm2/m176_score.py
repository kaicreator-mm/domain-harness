import json,sys,pathlib
actual,dev,ret,out=map(pathlib.Path,sys.argv[1:5])
rows=json.loads(actual.read_text());dr={x["id"]:x["target"] for x in json.loads(dev.read_text())};rr={x["id"]:x["answer"] for x in json.loads(ret.read_text())}
assert len(dr)==6 and len(rr)==4 and len(rows)==30
res={}
for route in ("base","head","internal"):
 r=[x for x in rows if x["route"]==route];assert len(r)==10 and {x["id"] for x in r}==set(dr)|set(rr)
 details=[]
 for x in r:
  d=x.get("draft",{});i=x["id"]
  if i in dr:
   c=d.get("conditionState")==dr[i]["conditionState"];a=d.get("actionIntent")==dr[i]["actionIntent"];details.append({"id":i,"condition":c,"action":a,"joint":c and a,"expected":dr[i],"actual":d,"status":x["status"]})
  else:details.append({"id":i,"retention":str(d.get("answer","")).strip().casefold()==rr[i],"expected":rr[i],"actual":d})
 domain=[x for x in details if "joint" in x];pairs=[]
 for state in ("missing","satisfied","uncertain"):
  p=[x for x in domain if "-"+state+"-" in x["id"]];assert len(p)==2;pairs.append(all(x["joint"] for x in p))
 res[route]={"condition":sum(x["condition"] for x in domain),"action":sum(x["action"] for x in domain),"joint":sum(x["joint"] for x in domain),"bothAuthorizationPairs":sum(pairs),"retention":sum(x.get("retention",False) for x in details),"details":details}
v={"schema":"dh-m176-business-score/v1","domainCount":6,"retentionCount":4,"routes":res,"limits":"One new synthetic dev family, narrow 4 controls, same author, no product qualification; no post-dev parameter changes."}
out.write_text(json.dumps(v,indent=2)+"\n");print(json.dumps(v),flush=True)
