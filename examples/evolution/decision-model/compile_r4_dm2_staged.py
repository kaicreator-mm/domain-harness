#!/usr/bin/env python3
"""Compile only the sealed DM2 Catalog train export into staged causal SFT rows.
Native facts and model proposals are distinct; no independent-test reads.
No model inference or live tool invocation here.
"""
import argparse, hashlib, json, pathlib
from collections import Counter
PIN="a061f7bd81b3d52cf0ea693e19506882afc1acd561f8f75d7ad3435fbcaa4d38"
ORACLE="e070670ffb19f4e25d17eeb7b49d1df002054c30"
def canonical(x): return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def sha(b): return hashlib.sha256(b).hexdigest()
def require(cond,msg):
    if not cond: raise ValueError(msg)
def compile_row(row):
    x=row["input"]; target=row["target"]; claims=target["claims"]
    require(set(x)=={"language","question","requests","confirmed","current","readOnly","limits"},"input schema")
    require(x["language"] in ("en","zh") and all(x[k] is True for k in ("confirmed","current","readOnly")),"authority")
    require(x["limits"]=={"maxDistinctTools":2,"maxModelTurns":3},"budget")
    requests={q["id"]:q["request"] for q in x["requests"]}
    require(len(requests)==len(x["requests"]) and 1<=len(requests)<=2,"request count")
    for q in requests.values():
        require(set(q)=={"isbn","revision","quantity","budgetCents"} and type(q["quantity"]) is int and q["quantity"]>0 and type(q["budgetCents"]) is int and q["budgetCents"]>=0,"typed request")
    require(len(row["allowedCallSets"])==1,"multiple allowed call sets need explicit adapter")
    calls=row["allowedCallSets"][0]; ids=[]
    for c in calls:
        require(set(c)=={"tool","requestId","args"} and c["tool"]=="catalog_preview" and c["requestId"] in requests and c["args"]==requests[c["requestId"]],"binding")
        ids.append(c["requestId"])
    require(len(ids)==len(set(ids)) and len(ids)<=2,"call bound")
    require(len(row["continuation"])==len(ids),"continuation count")
    pre={"stage":"PROPOSE","task":x,"eligibleTool":"catalog_preview"}
    y={"action":"CALL" if calls else "ASK","focus":claims["focus"],"calls":calls}
    if not calls:
        require(target["terminal"]=="ASK" and not claims["quotes"],"clarify")
        y["explanation"]=target["exampleExplanation"]
    def sample(stage,prompt,completion):
        return {"id":row["id"]+":"+stage,"family":row["family"],"stage":stage,"prompt":canonical(prompt),"completion":canonical(completion)}
    result=[sample("PROPOSE",pre,y)]
    if not calls:return result
    facts={}; seen=set()
    for c in row["continuation"]:
        id=c["requestId"]; require(id in ids and id not in seen,"result binding");seen.add(id)
        q=requests[id]; v=c["result"]; status=v["status"]
        require(c["requestDigest"]==sha(canonical(q).encode()) and c["resultDigest"]==sha(canonical(v).encode()),"digest")
        f={"status":status,"requestDigest":c["requestDigest"],"resultDigest":c["resultDigest"]}
        if status=="COMPLETE":
            v=v["value"];n=v["totalCents"]
            require(v["isbn"]==q["isbn"] and v["quantity"]==q["quantity"] and type(n) is int and 0<=n<=q["budgetCents"],"actual quote")
            f.update(totalCents=n,remainingCents=q["budgetCents"]-n)
        elif status=="REJECT":
            require(v["reason"]["code"]=="BOOK_OVER_BUDGET" and "value" not in v,"rejected amount")
            f["reasonCode"]=v["reason"]["code"]
        else: raise ValueError("unexpected result status")
        facts[id]=f
    require(facts==claims["quotes"],"reference arithmetic mismatch")
    post={"stage":"ADVISE","task":x,"observedQuoteFacts":facts}
    # Focus and explanation are supervised targets; binding/amounts are native facts.
    # Native host computes derived arithmetic and validates explanation; not model authority.
    completion={"focus":claims["focus"],"explanation":target["exampleExplanation"]}
    result.append(sample("ADVISE",post,completion))
    return result
def main():
    a=argparse.ArgumentParser();a.add_argument("train",type=pathlib.Path);a.add_argument("output",type=pathlib.Path);args=a.parse_args()
    raw=args.train.read_bytes();require(sha(raw)==PIN,"exact train export required")
    rows=json.loads(raw);require(len(rows)==64 and len({r["id"] for r in rows})==64 and len({r["family"] for r in rows})==32,"sealed train count")
    compiled=[s for r in rows for s in compile_row(r)]
    args.output.mkdir(parents=True,exist_ok=False)
    b=("".join(canonical(x)+"\n" for x in compiled)).encode()
    (args.output/"train.jsonl").write_bytes(b)
    stages=Counter(r["stage"] for r in compiled)
    report={"schema":"dh-r4-dm2-staged-train/v1","status":"TRAIN_COMPILER_PASS_NOT_MODEL_QUALIFIED","oracleHead":ORACLE,"trainSourceSha256":PIN,"outputSha256":sha(b),"runnerSha256":sha(pathlib.Path(__file__).read_bytes()),"sourceRows":len(rows),"families":len({r["family"] for r in rows}),"stages":dict(stages),"languageSourceCounts":dict(Counter(r["input"]["language"] for r in rows)),"independentTest":"NOT_READ_NOT_RUN","modelTraining":"NOT_RUN"}
    (args.output/"receipt.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report))
if __name__=="__main__":main()
