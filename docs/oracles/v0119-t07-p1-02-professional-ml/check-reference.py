#!/usr/bin/env python3
"""Independent reference/checker: standard library only; no SDK, sklearn, or solver import."""
import itertools
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
def read(name):
    return json.loads((HERE / name).read_text(encoding="utf-8"))

def require(condition, why):
    if not condition:
        raise AssertionError(why)

def tasks_from(data, predictions):
    return [{**{k:v for k,v in t.items() if k != "predictionIndex"},
             "duration": predictions[t["predictionIndex"]] if "predictionIndex" in t else t["duration"]}
            for t in data["tasks"]]

def feasible(tasks, policy, starts):
    by = {t["id"]:t for t in tasks}
    if set(starts) != set(by) or any(type(s) is not int for s in starts.values()):
        return False
    for t in tasks:
        s = starts[t["id"]]
        if s < 0 or s + t["duration"] > policy["horizon"]:
            return False
        if any(starts[p] + by[p]["duration"] > s for p in t["after"]):
            return False
        if set(range(s, s+t["duration"])) & set(policy["closed"].get(t["machine"], [])):
            return False
    for a,b in itertools.combinations(tasks,2):
        if a["machine"] == b["machine"]:
            x,y = starts[a["id"]],starts[b["id"]]
            if max(x,y) < min(x+a["duration"], y+b["duration"]):
                return False
    return True

def makespan(tasks, starts):
    return max(starts[t["id"]]+t["duration"] for t in tasks)

def chain_starts(tasks, order, horizon):
    ts = [t for t in tasks if t["order"] == order]
    by = {t["id"]:t for t in ts}
    for positions in itertools.product(range(horizon), repeat=len(ts)):
        s = dict(zip(by,positions))
        if all(s[t["id"]]+t["duration"] <= horizon and
               all(s[p]+by[p]["duration"] <= s[t["id"]] for p in t["after"])
               for t in ts):
            yield s

def reference():
    d,e = read("inputs.json"),read("expected.json")
    m = d["modelInput"]
    require(d["fixtureId"] == e["fixtureId"] and d["synthetic"] and e["reference"]["synthetic"], "fixture identity")
    require(len(m["features"]) == len(m["targets"]) == 6 and m["neighbors"] == 3, "fixture shape")
    require(all(q not in m["features"] for q in m["query"]), "held-back query")
    pred,neighbors = [],[]
    for q in m["query"]:
        ranked = sorted((sum((a-b)**2 for a,b in zip(x,q)),i) for i,x in enumerate(m["features"]))
        require(ranked[2][0] < ranked[3][0], "no tie at neighbor boundary")
        ids = [i for _,i in ranked[:m["neighbors"]]]
        neighbors.append([m["features"][i][0] for i in ids])
        total = sum(m["targets"][i] for i in ids)
        require(total % m["neighbors"] == 0,"integer slots")
        pred.append(total//m["neighbors"])
    require(neighbors == e["knn"]["neighborWorkloads"],"neighbors")
    require(pred == e["knn"]["predictions"] == e["reference"]["durations"],"prediction/reference")
    ts,p = tasks_from(d,pred),d["policy"]
    require([t["id"] for t in ts if t["stage"]=="repair"] == d["queryTaskIds"],"query-task mapping")
    optimum = min(makespan(ts,s) for a in chain_starts(ts,"a",p["horizon"])
                  for b in chain_starts(ts,"b",p["horizon"])
                  if feasible(ts,p,s:=a|b))
    w = e["schedule"]["oneFeasibleOptimalStarts"]
    require(feasible(ts,p,w) and makespan(ts,w) == optimum == e["schedule"]["makespan"],"independent optimum")
    return d,e,ts,optimum

def actual(path):
    d,e,ts,optimum = reference()
    r = json.loads(Path(path).read_text(encoding="utf-8"))
    require(r["fixtureId"] == d["fixtureId"],"actual fixture identity")
    require(re.fullmatch(r"[0-9a-f]{40}",r["sourceHead"]) is not None,"source HEAD")
    require(r["input"] == d["modelInput"],"exact model input only")
    require(r["policy"] == d["policy"],"exact business policy")
    require(r["actualMLCalls"] == e["actualMLCalls"],"one actual ML call")
    v = r["prediction"]
    require(bool(v["runId"]) and bool(v["scopeId"]),"actual occurrence refs")
    result = v["result"]
    require(result["implementation"] == "sklearn-knn-regression" and result["version"] == d["method"]["sklearnVersion"],"actual implementation identity")
    require(result["predictions"] == e["reference"]["durations"] and v["validation"] == "PASSED","actual verified prediction")
    require(v["reference"] == {"source":e["reference"]["source"],"durations":e["reference"]["durations"]},"separate reference")
    require(r["lineage"]["consumedTasks"] == ts and r["lineage"]["validation"] == "PASSED","exact prediction-to-task values")
    require(re.fullmatch(r"[0-9a-f]{64}",r["lineage"]["prediction"]) is not None,"prediction fingerprint shape")
    s = r["schedule"]
    require(bool(s["solver"]) and s["revision"] == d["policy"]["revision"],"solver and policy identity")
    require(feasible(ts,d["policy"],s["starts"]) and makespan(ts,s["starts"]) == s["makespan"] == optimum,"actual optimal business schedule")
    require(r["status"] == "WORKSHOP_PROFESSIONAL_ML_PASS_SCOPED" and r["independentScheduleValidation"] is True and r["effects"] == 0,"terminal and effect boundary")
    print(json.dumps({"status":"REFERENCE_REPORT_CHECK_PASS","fixtureId":d["fixtureId"],"prediction":result["predictions"],"makespan":optimum,"scope":"report values only; reviewer must independently verify actual job/source/lineage/authority"}))

if __name__ == "__main__":
    if len(sys.argv)==1:
        d,e,ts,optimum=reference()
        print(json.dumps({"status":"ORACLE_SELF_CHECK_PASS","fixtureId":d["fixtureId"],"predictions":e["knn"]["predictions"],"makespan":optimum,"scope":"reference only, no product inference or solver"}))
    elif len(sys.argv)==2:
        actual(sys.argv[1])
    else:
        raise SystemExit("usage: check-reference.py [actual-report.json]")
