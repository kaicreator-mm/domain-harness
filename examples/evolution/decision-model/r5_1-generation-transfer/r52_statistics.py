"""Paired family bootstrap of already frozen executed outcomes; no model selection/tuning."""
import json,random,statistics,hashlib,sys
from pathlib import Path
root=Path(sys.argv[1])
def read(n):return json.loads((root/n).read_bytes())
def sha(n):return hashlib.sha256((root/n).read_bytes()).hexdigest()
s=read("summary.json");a=read("workflow-receipts.json");assert sha("workflow-receipts.json")==s["rawReceiptSha256"]
out=[]
for v in s["comparisons"]:
    rows=[x for x in a if x["split"]==v["split"] and x["route"] in (v["route"],v["control"])]
    d={}
    for x in rows:
        k=x["family"];d.setdefault(k,{}).setdefault(x["route"],[]).append(x["expected"])
    assert len(d)==16 and all(set(g)=={v["route"],v["control"]} and all(len(z)==5 for z in g.values()) for g in d.values())
    gains=[statistics.mean(g[v["control"]])-statistics.mean(g[v["route"]]) for k,g in sorted(d.items())]
    assert abs(statistics.mean(gains)-v["gain"])<1e-12
    rng=random.Random(123);b=sorted(statistics.mean(rng.choices(gains,k=16)) for _ in range(10000));ci=[b[249],b[9749]]
    out.append({**v,"pairedFamilies":16,"ci95":ci,"positiveUtility":v["positivePointGate"] and ci[0]>0})
z={"status":"ACTUAL_SCOPED_PAIRED_FAMILY_EVALUATION","sourceSummarySha256":sha("summary.json"),"sourceRawReceiptSha256":sha("workflow-receipts.json"),"seed":123,"samples":10000,"comparisons":out,"positiveUtilityCount":sum(x["positiveUtility"] for x in out),"limitation":"One registered train-fitted structured pressure-cost comparator not executed; native-pressure and simple direct linear comparator executed and selected on dev. Old domain proxy not original law. No formal qualification."}
(root/"paired-statistics.json").write_text(json.dumps(z,sort_keys=True,separators=(",",":"))+"\n")
print(json.dumps(z))
