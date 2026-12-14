"""Bounded generic legal-action cost reference preparation (research only).
No model fitting or heldout-derived tuning in prepare/verify. Existing portable
cost trainer and native legal-mask projection are reused.
"""
import argparse, hashlib, json, math
from pathlib import Path
from legal_queue_adapter import legal,project_legal_states
HERE=Path(__file__).resolve().parent
SOURCE="R52_REGISTERED_TABULAR_COST_REFERENCE"
SPLITS=("dev","original","range","mechanism")
def need(v,m):
    if not v:raise ValueError(m)
def read(p):return json.loads(p.read_bytes())
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
def digest(x):return hashlib.sha256(canon(x).encode()).hexdigest()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,x):p.write_text(canon(x)+"\n",encoding="utf-8")
def registration(root):
    r=read(root/"registration.json")
    need(set(r)=={"schema","scopeId","contract","recipes","lossCap","law","sourceDescription","controls"} and r["schema"]=="r52-tabular-cost-registration/v1","registration fields")
    need(isinstance(r["scopeId"],str) and r["scopeId"].startswith("r5.2.dm1.") and r["scopeId"].endswith("/v1"),"versioned research scope")
    need(all(isinstance(r[k],str) and r[k].strip() for k in ("law","sourceDescription")),"source and mechanism")
    need(type(r["lossCap"]) in (int,float) and math.isfinite(r["lossCap"]) and r["lossCap"]>0,"loss cap")
    contract=r["contract"];need(set(contract)=={"fields","flags","actions","costs"},"native contract")
    registry=read(HERE/"registry.json")["recipes"]
    need(isinstance(r["recipes"],list) and r["recipes"] and len(set(r["recipes"]))==len(r["recipes"]) and all(k in registry and registry[k]["objective"]=="cost-regression" for k in r["recipes"]),"cost recipes")
    need(isinstance(r["controls"],list) and r["controls"] and all(isinstance(x,str) and x for x in r["controls"]) and len(set(r["controls"]))==len(r["controls"]),"declared control identities")
    # Reuse common config validator with the real contract.
    from generate import validate
    validate({"schema":"dm1-generation-config/v1","scopeId":r["scopeId"],"source":SOURCE,"recipe":r["recipes"][0],"families":48,"dataSha256":"0"*64,**contract})
    return r
def check_rows(rows,r,n,with_realized):
    c=r["contract"];ids=set();counts={};visible_digests=set()
    need(isinstance(rows,list) and len(rows)==5*n,"split size")
    for z in rows:
        need(set(z)==({"id","family","visible","costs","realized"} if with_realized else {"id","family","visible","costs"}),"row fields")
        need(all(isinstance(z[k],str) and z[k] for k in ("id","family")) and z["id"] not in ids,"row identity")
        ids.add(z["id"]);counts[z["family"]]=counts.get(z["family"],0)+1
        v=z["visible"];need(set(v)==set(c["fields"]+list(c["flags"].values())),"visible schema")
        need(all(type(v[k]) is bool for k in c["flags"].values()),"flags")
        need(all(type(v[k]) in (int,float) and math.isfinite(v[k]) and 0<=v[k]<=1 for k in c["fields"]),"features")
        mask=legal(v,c["flags"],c["actions"])
        for key in (["costs","realized"] if with_realized else ["costs"]):
            need(set(z[key])==set(mask) and all(type(x) in (int,float) and math.isfinite(x) and 0<=x<=r["lossCap"] for x in z[key].values()),"exact legal costs")
        visible_digests.add(digest(v))
    need(len(counts)==n and set(counts.values())=={5},"family shape")
    return ids,set(counts),visible_digests
def expected_config(r,train_sha,recipe,n):
    return {"schema":"dm1-generation-config/v1","scopeId":r["scopeId"],"source":SOURCE,"recipe":recipe,"families":n,"dataSha256":train_sha,**r["contract"]}
def prepare(root):
    r=registration(root);p=root/"train-export.json";d=read(p)
    need(set(d)=={"schema","scopeId","familyOrder","states"} and d["schema"]=="r52-tabular-cost-train/v1" and d["scopeId"]==r["scopeId"],"train schema")
    ids,fam,vis=check_rows(d["states"],r,48,False)
    need(isinstance(d["familyOrder"],list) and len(d["familyOrder"])==48 and set(d["familyOrder"])==fam,"train family order")
    split_info={}
    for s in SPLITS:
        p=root/(s+".json");rows=read(p);i,f,v=check_rows(rows,r,16,True)
        need(not ids&i and not fam&f,"cross-split identity overlap")
        need(not vis&v,"cross-split exact visible duplicate")
        ids|=i;fam|=f;vis|=v
        split_info[s]={"sha256":sha(p),"rows":len(rows),"families":len(f)}
    train_sha=sha(root/"train-export.json")
    configs={}
    for recipe in r["recipes"]:
        for n in (24,48):
            c=expected_config(r,train_sha,recipe,n);name=f"config-{recipe}-{n}.json";configs[name]=digest(c)
            need(not (root/name).exists(),"config output exists")
    need(not (root/"reference-manifest.json").exists(),"manifest output exists")
    for recipe in r["recipes"]:
        for n in (24,48):write(root/f"config-{recipe}-{n}.json",expected_config(r,train_sha,recipe,n))
    m={"schema":"r52-tabular-cost-reference/v1","scopeId":r["scopeId"],"registrationSha256":sha(root/"registration.json"),"trainSha256":train_sha,"configs":configs,"splits":split_info,"trainFamilies":48,"trainRows":240,"limits":"research-only bounded three-action normalized tabular cost reference; no source authenticity or independence inferred from bytes alone"}
    write(root/"reference-manifest.json",m);return {"manifestSha256":sha(root/"reference-manifest.json"),"manifest":m}
def project_registered(c,root,fields,digest_fn,sha_fn,reference_sha256):
    # Training reads ONLY registration, train-export, manifest; no dev/test files.
    need(isinstance(reference_sha256,str) and len(reference_sha256)==64 and sha(root/"reference-manifest.json")==reference_sha256,"external reference pin")
    r=registration(root);m=read(root/"reference-manifest.json")
    need(m["schema"]=="r52-tabular-cost-reference/v1" and m["scopeId"]==c["scopeId"]==r["scopeId"] and m["registrationSha256"]==sha(root/"registration.json"),"reference registration")
    need(m["trainSha256"]==c["dataSha256"]==sha(root/"train-export.json"),"train pin")
    need(c==expected_config(r,m["trainSha256"],c["recipe"],c["families"]) and c["recipe"] in r["recipes"] and m["configs"][f'config-{c["recipe"]}-{c["families"]}.json']==digest_fn(c),"registered config")
    d=read(root/"train-export.json");need(d["schema"]=="r52-tabular-cost-train/v1" and d["scopeId"]==c["scopeId"],"source scope")
    check_rows(d["states"],r,48,False)
    x,used,meta=project_legal_states(c,d,fields,digest_fn,r["lossCap"])
    return x,used,{**meta,"status":"REGISTERED_SCOPED_COST_REFERENCE","referenceManifestSha256":reference_sha256,"registrationSha256":m["registrationSha256"],"trainSha256":m["trainSha256"],"limits":m["limits"]}
if __name__=="__main__":
    a=argparse.ArgumentParser();a.add_argument("root",type=Path);p=a.parse_args();print(canon(prepare(p.root)))
