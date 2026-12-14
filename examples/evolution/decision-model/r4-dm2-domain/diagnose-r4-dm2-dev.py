"""Re-score the frozen R4 development screen; no model inference or heldout test."""
import argparse,hashlib,json,pathlib
from collections import Counter
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def main():
 a=argparse.ArgumentParser();a.add_argument("receipt",type=pathlib.Path);a.add_argument("oracle",type=pathlib.Path);a.add_argument("output",type=pathlib.Path);args=a.parse_args()
 raw=args.receipt.read_bytes();assert sha(raw)=="5e9314bca792226691ccab77b23342362e27a383a343200d0ac8b8d447f10de1"
 v=json.loads(raw);m=args.oracle/"manifest.json";assert sha(m.read_bytes())=="a24cbe031d4910ed3e5e014f5190348a4a880bfa408121b66c6b1ab49dd3a97e"
 manifest=json.loads(m.read_bytes());p="L/validation/references.json";b=(args.oracle/p).read_bytes();assert sha(b)==manifest["files"][p]["sha256"];refs={r["id"]:r for r in json.loads(b)}
 totals={}
 for name,mode in v["modes"].items():
  results=[]
  for r in mode["rows"]:
   expected=refs[r["id"]];proposal=r["pre"]["parsed"];host=r["host"];post=r["post"]
   is_obj=isinstance(proposal,dict);action=proposal.get("action") if is_obj else None
   should_ask=expected["terminal"]=="ASK";wanted_action="ASK" if should_ask else "CALL"
   valid_action=(action==wanted_action and host["status"]==("ASK" if should_ask else "OBSERVED"))
   calls=proposal.get("calls") if is_obj else None
   exact=valid_action and isinstance(calls,list) and any(sorted(map(canon,calls))==sorted(map(canon,s)) for s in expected["allowedCallSets"])
   focus=bool(is_obj and proposal.get("focus")==expected["claims"]["focus"])
   facts=bool(valid_action and host["observedQuoteFacts"]==expected["claims"]["quotes"])
   p=post["parsed"] if post else None
   post_schema=bool(isinstance(p,dict) and isinstance(p.get("explanation"),str) and p.get("focus")==expected["claims"]["focus"])
   gate=bool(exact and focus and facts and (should_ask or post_schema))
   results.append({"id":r["id"],"proposalJson":is_obj,"validExpectedAction":valid_action,"correctCallSet":bool(exact),"focusMatch":focus,"factsMatch":facts,"expectedAsk":should_ask,"correctAsk":bool(should_ask and valid_action and exact and focus),"proposalFocus":proposal.get("focus") if is_obj else None,"hostStatus":host["status"],"nativeCalls":host["calls"],"postJson":bool(r["postJson"]),"postSchemaAndFocus":post_schema,"necessaryGate":gate,"effects":host["effects"]})
  counts={k:sum(r[k] for r in results) for k in ["proposalJson","validExpectedAction","correctCallSet","focusMatch","factsMatch","expectedAsk","correctAsk","nativeCalls","postJson","postSchemaAndFocus","necessaryGate","effects"]}
  counts["cases"]=len(results);counts["proposalFocusDistribution"]=dict(Counter(r["proposalFocus"] or "UNSPECIFIED" for r in results))
  totals[name]={"counts":counts,"rows":results}
 out={"schema":"dh-r4-dm2-development-diagnostics/v1","status":"DEVELOPMENT_NEGATIVE_RESULT_NOT_QUALIFIED","sourceReceiptSha256":sha(raw),"runnerSha256":sha(pathlib.Path(__file__).read_bytes()),"modes":totals,"scoreCorrection":"Invalid proposals with empty call sets/facts must not count as exact calls/facts; valid expected action and host status required. Necessary gate is not semantic qualification.","observedFailure":"Focus collapse, missing calls, missed ASK, unsupported generated amounts. Read-only guard validated binding but not semantic intent; post text is untrusted and must not be adopted.","independentTest":"NOT_READ_NOT_RUN"}
 args.output.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n");print(json.dumps({k:v["counts"] for k,v in totals.items()}))
if __name__=="__main__":main()
