import copy,json
from pathlib import Path
from generate import validate,project,digest
from legal_queue_adapter import project_legal
c=json.loads(Path("novel-48.json").read_bytes());d=json.loads(Path("novel/train-export.json").read_bytes());r,fields=validate(c)
rows,consumed,seal=project(c,Path("novel"),r,fields)
assert len(rows)==384 and seal["nativeForcedStatesExcluded"]==96
n=0
for mut in [lambda z:z["states"][2]["costs"].update(ADD_WORKER=0),lambda z:z["states"][0]["costs"].pop("HOLD"),lambda z:z["states"][0]["visible"].update(hidden=0),lambda z:z["states"][0]["visible"].update(overload=0),lambda z:z["states"][0]["costs"].update(HOLD=float("nan")),lambda z:z["states"][1].update(id=z["states"][0]["id"]),lambda z:z["states"][0]["costs"].update(HOLD=-1),lambda z:z["familyOrder"].__setitem__(1,z["familyOrder"][0])]:
    x=copy.deepcopy(d);mut(x)
    try:project_legal(c,x,fields,digest)
    except ValueError:n+=1
    else:raise AssertionError("bad source accepted")
x=copy.deepcopy(c);x["source"]="FORMAL_SEALED_QUEUE"
try:validate(x)
except ValueError:n+=1
else:raise AssertionError("formal gate bypassed")
assert n==9
print(json.dumps({"legalProjectionRows":len(rows),"forcedExcluded":seal["nativeForcedStatesExcluded"],"negativeTests":n,"formalGate":"CLOSED"}))
