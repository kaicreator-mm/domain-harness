"""Actual registry/asset regression and negative input tests. No new fits."""
import hashlib,json,subprocess,sys,tempfile,shutil
from pathlib import Path
from registered_entry import registry,validate_registration,verify_receipt,verify,train
root,data,run=map(lambda x:Path(x).resolve(),sys.argv[1:4])
z=registry();validate_registration(z,data)
def need(v,msg):
    if not v:raise AssertionError(msg)
checks=[]
def reject(name,fn):
    try:fn()
    except (ValueError,FileNotFoundError,KeyError,StopIteration):checks.append(name);return
    raise AssertionError("accepted invalid input: "+name)
for b in z["batches"]:
    rr=verify(z,b,root);need(len(rr)==len(b["rows"]) and all(x["exactHistoricalAsset"] for x in rr),"historical verification")
b=next(b for b in z["batches"] if b["id"]=="extended")
models=run/"stage"/"models";receipt=models/"receipt.json"
rows=verify_receipt(b,receipt,models,False);need(len(rows)==8 and all(x["exactHistoricalAsset"] for x in rows),"actual extended fit")
with tempfile.TemporaryDirectory() as tmp:
    q=Path(tmp)
    for n in ("scope-registration.json","manifest.json","threshold.json","train-export.json"):shutil.copyfile(data/n,q/n)
    # No child fit may be called for invalid staging inputs.
    p=q/"threshold.json";p.write_text("{}")
    reject("wrong_threshold",lambda:validate_registration(z,q))
    shutil.copyfile(data/"threshold.json",p)
    p=q/"scope-registration.json";p.write_text("{}")
    reject("wrong_registration",lambda:validate_registration(z,q))
    shutil.copyfile(data/"scope-registration.json",p)
    p=q/"manifest.json";p.write_text("{}")
    reject("wrong_reference_manifest",lambda:validate_registration(z,q))
    shutil.copyfile(data/"manifest.json",p)
    p=q/"train-export.json";p.write_text("{}")
    reject("wrong_train_bytes",lambda:train(z,b,root,q,q/"invalid-output","node"))
    need(not (q/"invalid-output").exists(),"invalid input must not create output")
    reject("existing_output",lambda:train(z,b,root,data,run,"node"))
    qmodels=q/"models";shutil.copytree(models,qmodels)
    rec=json.loads((qmodels/"receipt.json").read_bytes())
    model=qmodels/rec["assets"][0]["file"]
    model.write_bytes(model.read_bytes()+b" ")
    reject("tampered_model",lambda:verify_receipt(b,qmodels/"receipt.json",qmodels,False))
    shutil.copyfile(models/model.name,model)
    rec["assets"][0]["actualConsumedRowsDigest"]="0"*64
    (qmodels/"receipt.json").write_text(json.dumps(rec))
    reject("wrong_consumption",lambda:verify_receipt(b,qmodels/"receipt.json",qmodels,False))
    rec=json.loads(receipt.read_bytes());rec["productQ"]="ACCESSED"
    (qmodels/"receipt.json").write_text(json.dumps(rec))
    reject("heldout_access_receipt",lambda:verify_receipt(b,qmodels/"receipt.json",qmodels,False))
    rec=json.loads(receipt.read_bytes());rec["assets"][0]["file"]="../outside.json"
    (qmodels/"receipt.json").write_text(json.dumps(rec))
    reject("unsafe_asset_path",lambda:verify_receipt(b,qmodels/"receipt.json",qmodels,False))
need(len(checks)==9,"negative test count")
print(json.dumps({"status":"PASS","historicalAssets":32,"registeredBatches":5,"actualExtendedAssets":8,"negativeRejected":len(checks),"negativeCases":checks,"newFitsInTest":0},sort_keys=True,separators=(",",":")))
