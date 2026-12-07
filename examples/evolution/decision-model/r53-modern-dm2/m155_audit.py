"""Post-execution evidence verification; never supplies reference labels to inference."""
import argparse,json,pathlib
from collections import Counter
import m154_mc03 as mc
REF_BLOB="0866d07f92b75f3a197f44b880a19af343f5c4ae"
D0_SHA="e74bf3e743e59dfeaefe784c35acf8da7ac30bcf3fef791a1822f6f71bf33825"
def digest(x):return mc.sha(mc.canon(x).encode())
def read(path):return json.loads(path.read_bytes())
def ref_panel(path,rows):
 raw=path.read_bytes()
 import hashlib
 blob=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
 mc.require(blob==REF_BLOB,"REFERENCE_PIN")
 refs=json.loads(raw);mc.require([x["id"] for x in refs]==[x["id"] for x in rows],"REFERENCE_PANEL")
 return {x["id"]:x for x in refs}
def proposal_equal(p,q):
 return isinstance(p,dict) and set(p)==set(q) and p["action"]==q["action"] and p["focus"]==q["focus"] and sorted(p["requestIds"])==sorted(q["requestIds"])
def bind_actual(row,proposal,host,seen):
 mc.require(host["status"]=="OBSERVED" and host["effects"]==0 and host["calls"]==2 and len(host["receipts"])==2,"HOST_CALL_SET")
 req={x["id"]:x["request"] for x in row["task"]["requests"]};facts={};links={}
 mc.require([x["requestId"] for x in host["receipts"]]==proposal["requestIds"],"PROPOSAL_RECEIPT_ORDER")
 for r in host["receipts"]:
  i=r["requestId"];q=req[i];v=r["result"]
  mc.require(r["runId"] and r["scopeId"] and r["runId"] not in seen,"DUPLICATE_RUN")
  seen.add(r["runId"])
  mc.require(r["requestDigest"]==digest(q) and r["resultDigest"]==digest(v),"REQUEST_RESULT_DIGEST")
  if v["status"]=="COMPLETE":
   x=v["value"];n=x["totalCents"]
   mc.require(x["isbn"]==q["isbn"] and x["quantity"]==q["quantity"] and type(n) is int and 0<=n<=q["budgetCents"],"VERIFIED_RESULT")
   facts[i]={"status":"COMPLETE","totalCents":n,"remainingCents":q["budgetCents"]-n}
  else:
   mc.require(v["status"]=="REJECT" and v["reason"]["code"]=="BOOK_OVER_BUDGET" and "value" not in v,"REJECT_NO_AMOUNT")
   facts[i]={"status":"REJECT","reasonCode":v["reason"]["code"]}
  links[i]={k:r[k] for k in ("requestDigest","resultDigest","runId","scopeId")}
 mc.require(host["links"]==links and host["post"]["observedQuoteFacts"]==facts and host["post"]["focus"]==proposal["focus"],"POST_BINDING")
 mc.require(host["post"]["question"]==row["task"]["question"] and host["post"]["language"]==row["task"]["language"],"POST_TASK")
 return facts
def d0_audit(panel,refs,raw_path,receipt):
 raw=raw_path.read_bytes();mc.require(mc.sha(raw)==D0_SHA==receipt["rowsSha256"],"D0_PIN")
 actual=json.loads(raw);mc.require(len(actual)==8 and [x["id"] for x in actual]==[r["id"] for r in panel],"D0_ROWS")
 seen=set()
 for row,x in zip(panel,actual):
  ref=refs[row["id"]];mc.require(proposal_equal(x["proposal"],ref["expectedProposal"]),"D0_PROPOSAL")
  facts=bind_actual(row,x["proposal"],x["host"],seen)
  mc.require(facts==x["native"]["facts"]==ref["facts"] and x["native"]["links"]==x["host"]["links"],"D0_FACTS")
 mc.require(len(seen)==receipt["actualNativeCalls"]==16 and receipt["effects"]==0,"D0_RECEIPT")
 return {"rows":8,"factsExact":8,"uniqueActualRuns":16,"newToolCalls":0,"scope":"Historical M153 D0 evidence only"}
def request_hash(msg,cap,schema=None):
 body={"messages":msg,"temperature":0,"seed":154,"max_tokens":cap,"stream":False,"chat_template_kwargs":{"enable_thinking":False}}
 if schema:body["response_format"]={"type":"json_schema","schema":schema}
 return digest(body)
def model_audit(panel,refs,actual_path,run):
 raw=actual_path.read_bytes();rec=run["evaluation"]
 mc.require(run["status"]=="ACTUAL_DEV_COMPLETE_PENDING_SEMANTIC_REVIEW" and rec["rowsSha256"]==mc.sha(raw),"ACTUAL_RUN_PIN")
 mc.require(run["modelSha256"]==mc.MODEL_SHA and run["runtimeCommit"]==mc.UPSTREAM and run["headroomMiB"]>=1024 and run["cleanUnload"] is True,"RUNTIME_GATE")
 rows=json.loads(raw);mc.require([(x["route"],x["id"]) for x in rows]==[(r,x["id"]) for r in ("D1","D2") for x in panel],"EXACT_MATCHED_ROWS")
 seen=set();cache={};review=[];total_calls=0;inputs={r["id"]:r for r in panel}
 for x in rows:
  row=inputs[x["id"]];route=x["route"];ref=refs[x["id"]];key=(route,row["family"]);status=x["status"]
  mc.require(x["family"]==row["family"] and x["effects"]==0,"CASE_AUTHORITY")
  proposal=x["proposalReply"];mc.require(proposal["requestSha256"]==request_hash(mc.messages(row,route),128,mc.SCHEMA),"PROPOSAL_VISIBLE_INPUT")
  first=key not in cache
  if not first:mc.require(cache[key]==proposal,"PAIRED_PROPOSAL_REUSE")
  else:cache[key]=proposal
  actual_calls=0;facts=None;answer=None;proposal_ok=False
  if status=="PROPOSAL_INVALID":
   mc.require("execution" not in x and "adviceReply" not in x,"INVALID_EXECUTED")
   try:mc.parse_proposal(mc.unpack(proposal["response"],128))
   except (ValueError,TypeError,KeyError,AttributeError):pass
   else:raise ValueError("VALID_PROPOSAL_MARKED_INVALID")
  else:
   p=mc.parse_proposal(mc.unpack(proposal["response"],128));mc.require(p==x["proposal"],"MODEL_PROPOSAL_PARITY")
   proposal_ok=proposal_equal(p,ref["expectedProposal"])
   h=x["execution"]
   if status=="HOST_REJECTED":
    mc.require(h["status"]=="REJECT_PROPOSAL" and h["calls"]==h["effects"]==0 and not h["receipts"] and "adviceReply" not in x,"HOST_REJECT_BINDING")
   else:
    mc.require(status in ("ADVICE_INVALID","SCREEN_FAIL_NUMBER","SEMANTIC_REVIEW_REQUIRED"),"STATUS")
    facts=bind_actual(row,p,h,seen);actual_calls=2
    mc.require(facts==h["nativeFacts"]["facts"] and x["postFactDigest"]==digest(facts),"OBSERVED_FACTS")
    adv=x["adviceReply"]
    mc.require(adv["requestSha256"]==request_hash(mc.messages(row,route,facts),192),"ACTUAL_FACT_CONSUMPTION_REQUEST")
    if status=="ADVICE_INVALID":
     try:mc.unpack(adv["response"],192)
     except ValueError:pass
     else:raise ValueError("VALID_ADVICE_MARKED_INVALID")
    else:
     answer=mc.unpack(adv["response"],192);mc.require(answer==x["advice"],"ADVICE_PARITY")
     import unicodedata
     num=any(unicodedata.category(c).startswith("N") or unicodedata.category(c)=="Sc" for c in answer)
     mc.require(num==x["numericOrCurrency"] and num==(status=="SCREEN_FAIL_NUMBER"),"NUMERIC_SCREEN")
  calls=int(first)+int("adviceReply" in x);total_calls+=calls
  mc.require(x["modelCalls"]==calls and x["actualNativeCalls"]==actual_calls,"CALL_ACCOUNTING")
  review.append({"route":route,"id":row["id"],"proposalExact":proposal_ok,"factsExact":facts==ref["facts"],"status":status,"answer":answer,"expectedSemantic":ref["required"],"commonRubric":ref["common"],"semanticVerdict":"PENDING" if status=="SEMANTIC_REVIEW_REQUIRED" and proposal_ok and facts==ref["facts"] else "NOT_PASS_STRUCTURAL_OR_SCREEN"})
 mc.require(len(cache)==8 and total_calls==rec["modelCalls"]<=24 and len(seen)==rec["actualNativeCalls"]<=32 and rec["effects"]==0,"TOTAL_ACCOUNTING")
 return {"status":"EVIDENCE_AUDITED_SEMANTIC_REVIEW_PENDING","actualRowsSha256":mc.sha(raw),"rows":review,"counts":dict(Counter(x["semanticVerdict"] for x in review)),"qualification":"NOT_EVALUATED"}
if __name__=="__main__":
 p=argparse.ArgumentParser()
 for k in ("panel","references","actual","receipt","out"):p.add_argument("--"+k,type=pathlib.Path,required=True)
 p.add_argument("--mode",choices=["D0","model"],required=True);a=p.parse_args()
 rows=mc.read_panel(a.panel);refs=ref_panel(a.references,rows);rec=read(a.receipt)
 result=d0_audit(rows,refs,a.actual,rec) if a.mode=="D0" else model_audit(rows,refs,a.actual,rec)
 mc.require(not a.out.exists(),"OUTPUT_EXISTS");mc.atomic(a.out,result);print(json.dumps(result if a.mode=="D0" else {k:v for k,v in result.items() if k!="rows"}))
