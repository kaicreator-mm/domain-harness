"""Generic domain pack integration and fail-closed tests, same queue reference."""
import copy,json,sys,shutil,tempfile
from pathlib import Path
from domain_pack import prepare,project_registered,sha,digest,read,write,check_rows,registration
from generate import validate,project
root=Path(sys.argv[1]);stage=Path(sys.argv[2]);fit=Path(sys.argv[3]);old=Path(sys.argv[4])
ref=sha(root/"reference-manifest.json");m=read(root/"reference-manifest.json");r=registration(root);c=read(root/"config-tree-cost-24.json")
a=read(fit/"receipt.json");b=read(old/"receipt.json")
assert a["candidateDigest"]==b["candidateDigest"] and a["consumedDigest"]==b["consumedDigest"] and a["reloadCount"]==264 and a["maxDelta"]<1e-9
recipe,fields=validate(c);x,used,meta=project(c,stage,recipe,fields,ref);assert len(x)==264 and used==a["consumedDigest"]
assert not any((stage/(s+".json")).exists() for s in ("dev","original","range","mechanism"))
checks=[]
def reject(name,fn):
    try:fn()
    except (ValueError,KeyError,FileNotFoundError):checks.append(name);return
    raise AssertionError("accepted "+name)
reject("missing_external_pin",lambda:project(c,stage,recipe,fields))
reject("wrong_external_pin",lambda:project(c,stage,recipe,fields,"0"*64))
bad=copy.deepcopy(c);bad["actions"]["ask"]="INVALID"
reject("wrong_contract",lambda:project(bad,stage,recipe,fields,ref))
bad=copy.deepcopy(c);bad["scopeId"]="r5.2.dm1.other/v1"
reject("wrong_scope",lambda:project(bad,stage,recipe,fields,ref))
bad=copy.deepcopy(c);bad["dataSha256"]="0"*64
reject("wrong_train_pin",lambda:project(bad,stage,recipe,fields,ref))
with tempfile.TemporaryDirectory() as t:
    tmp=Path(t)
    for n in ("registration","train-export","dev","original","range","mechanism"):shutil.copyfile(root/(n+".json"),tmp/(n+".json"))
    original=read(tmp/"dev.json")
    def mutate(name,fn):
        data=copy.deepcopy(original);fn(data);write(tmp/"dev.json",data);reject(name,lambda:prepare(tmp));write(tmp/"dev.json",original)
    mutate("cross_split_family",lambda d:[z.update(family=read(tmp/"train-export.json")["familyOrder"][0]) for z in d[:5]])
    mutate("cross_split_id",lambda d:d[0].update(id=read(tmp/"train-export.json")["states"][0]["id"]))
    def duplicate(d):
        z=read(tmp/"train-export.json")["states"][0];d[0].update(visible=z["visible"],costs=z["costs"],realized=z["costs"])
    mutate("cross_split_visible",duplicate)
    mutate("illegal_action_cost",lambda d:d[0]["costs"].update(UNBOUND=0))
    mutate("non_normalized_feature",lambda d:d[0]["visible"].update({r["contract"]["fields"][0]:1.1}))
    mutate("loss_out_of_bounds",lambda d:d[0]["realized"].update({next(iter(d[0]["realized"])):13}))
    mutate("duplicate_scenario_id",lambda d:d[1].update(id=d[0]["id"]))
    mutate("missing_legal_cost",lambda d:d[0]["costs"].pop(next(iter(d[0]["costs"]))))
    valid=prepare(tmp);assert valid["manifestSha256"]==ref
    reject("existing_manifest",lambda:prepare(tmp))
assert len(checks)==14
print(json.dumps({"status":"PASS","negativeRejected":len(checks),"cases":checks,"trainOnly":True,"exactCandidate":True,"exactConsumption":True,"reloadRows":264,"manifestSha256":ref,"noNewIndependentResearch":True},sort_keys=True,separators=(",",":")))
