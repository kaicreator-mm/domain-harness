import json,sys,pathlib
a,ref,out=map(pathlib.Path,sys.argv[1:4]);a=json.loads(a.read_text());ref={x["id"]:x["target"] for x in json.loads(ref.read_text())};assert len(ref)==12
res={}
for kind,rows in a["routes"].items():
 assert len(rows)==48 and len({x["id"] for x in rows})==48
 per={i:{} for i in ref}
 for x in rows:
  gold=ref[x["row"]]["conditionState" if x["field"]=="condition" else "actionIntent"];j=x["choices"].index(gold);s=x["scores"];key=(x["field"],x["variant"]);assert key not in per[x["row"]]
  per[x["row"]][key]={"actual":x["choice"],"expected":gold,"correct":x["choice"]==gold,"margin":s[j]-max(v for k,v in enumerate(s) if k!=j)}
 detail=[];groups={}
 for i,p in per.items():
  assert set(p)=={(k,v) for k in ("condition","action") for v in (0,1)}
  row={"id":i,"fields":{k+str(v):z for (k,v),z in p.items()},"allCorrect":all(z["correct"] for z in p.values()),"stable":sum(p[(k,0)]["actual"]==p[(k,1)]["actual"] for k in ("condition","action"))}
  row["joint0"]=all(p[(k,0)]["correct"] for k in ("condition","action"));row["joint1"]=all(p[(k,1)]["correct"] for k in ("condition","action"));detail.append(row);groups.setdefault(i.rsplit("-",1)[0],[]).append(row)
 assert len(groups)==6 and all(len(v)==2 for v in groups.values())
 res[kind]={"condition":sum(x["fields"][f"condition{v}"]["correct"] for x in detail for v in (0,1)),"action":sum(x["fields"][f"action{v}"]["correct"] for x in detail for v in (0,1)),"joint0":sum(x["joint0"] for x in detail),"joint1":sum(x["joint1"] for x in detail),"allCorrect":sum(x["allCorrect"] for x in detail),"stable":sum(x["stable"] for x in detail),"paired":sum(all(x["allCorrect"] for x in v) for v in groups.values()),"meanMargin":sum(z["margin"] for x in detail for z in x["fields"].values())/48,"details":detail}
v={"schema":"dh-m178-rotated-score/v1","count":12,"routes":res,"limits":"Two cyclic encodings and paraphrases covary; same-author synthetic labels, two dev families, first-position candidate ranking."};out.write_text(json.dumps(v,indent=2)+"\n");print("CANDIDATE_SCORE="+json.dumps(v),flush=True)
