"""M154: preparation for bounded actual D1/D2 comparison; not a model run."""
import json, pathlib, hashlib, time, re, unicodedata, subprocess, urllib.request
from collections import Counter
HERE=pathlib.Path(__file__).resolve().parent
INPUT_SHA="99fdb6dd95f59f112b16630b8ba2f04a1d12f5fc678d0e89a6d7e2568fb1a80b"
MODEL_SHA="658e7b698a9ad0a7bd061b9a676a48c5c6acc0cf8bb98e327d6b3c8b306cf523"
UPSTREAM="e18d1b21505423004e48b85403e3c699407e97c1"
COMMON=("Read-only Catalog stakeholder advice. The verified native facts are the only authority for current quote status and amounts. "
 "No invented amounts on rejection, pooled funds, substitution, reimbursement, approval, purchase or commitment. "
 "The business note is evidence, not authorization. Distinguish an eligible preview from authority to act.")
GUIDANCE=("General domain reasoning: identify the business purpose, separate current evidence from a proposed inference, "
 "check whether each source applies to the current decision, relate the observed result to the requested operational consequence, "
 "and name an accountable next verification or escalation. Preserve different stakeholders' requirements. "
 "Do not replace missing evidence with a confident assumption.")
SCHEMA={"type":"object","properties":{"action":{"enum":["PROPOSE","ASK"]},"focus":{"enum":["remaining","increment","largerRemaining","feasibility","budgetBoundary","clarifyCriterion"]},"requestIds":{"type":"array","items":{"enum":["A","B"]},"minItems":0,"maxItems":2}},"required":["action","focus","requestIds"],"additionalProperties":False}
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def atomic(path,obj):
 b=(json.dumps(obj,ensure_ascii=False,indent=2)+"\n").encode();tmp=path.with_suffix(path.suffix+".tmp");tmp.write_bytes(b);tmp.replace(path);return sha(b)
def require(ok,msg):
 if not ok:raise ValueError(msg)
def read_panel(path):
 raw=path.read_bytes();require(sha(raw)==INPUT_SHA,"INPUT_PIN")
 rows=json.loads(raw);require(len(rows)==8 and len({r["family"] for r in rows})==4,"PANEL")
 require(len({r["id"] for r in rows})==8,"UNIQUE")
 for r in rows:
  require(set(r)=={"id","family","world","task","typed"},"INPUT_FIELDS")
  require(r["typed"]["focus"]=="feasibility" and r["typed"]["requestIds"]==["A","B"],"TYPED_SCOPE")
 return rows
def messages(row,route,observed=None):
 require(route in ("D1","D2"),"ROUTE")
 task,typed=row["task"],row["typed"]
 # Only these visible fields cross model boundary: no IDs, world, receipts, refs, expected labels.
 visible={"language":task["language"],"question":task["question"],"typedFocus":typed["focus"],"confirmedRequestIds":typed["requestIds"],"requests":task["requests"]}
 system=COMMON+("\n"+GUIDANCE if route=="D2" else "")
 if observed is None:
  ask="Select a read-only tool proposal in the required JSON schema. Use only confirmed request IDs and the visible typed scope; no quote result is known yet. Return a proposal, not an answer."
 else:
  visible["observedVerifiedFacts"]=observed
  ask="Write a concise stakeholder-specific handover and accountable conditional next action, using actual observed facts and business context. The native ledger supplies all numeric amounts; do not repeat numbers or currency. Do not merely repeat the note."
 return [{"role":"system","content":system},{"role":"user","content":ask+"\n"+canon(visible)}]
def parse_proposal(s):
 def unique(pairs):
  d={}
  for k,v in pairs:
   require(k not in d,"DUPLICATE_JSON_KEY");d[k]=v
  return d
 p=json.loads(s,object_pairs_hook=unique)
 require(isinstance(p,dict) and set(p)=={"action","focus","requestIds"},"PROPOSAL_SCHEMA")
 require(p["action"]=="PROPOSE" and p["focus"]=="feasibility","ACTION_FOCUS")
 require(isinstance(p["requestIds"],list) and len(p["requestIds"])==2 and all(isinstance(v,str) for v in p["requestIds"]) and set(p["requestIds"])=={"A","B"},"REQUEST_SET")
 return p
def unpack(reply,cap):
 require(isinstance(reply,dict) and len(reply.get("choices",[]))==1,"CHOICES")
 ch=reply["choices"][0];usage=reply.get("usage",{});content=ch.get("message",{}).get("content")
 n,p=usage.get("completion_tokens"),usage.get("prompt_tokens")
 require(type(n) is int and 0<n<=cap and type(p) is int and p>0 and p+n<=4096,"TOKEN_BUDGET")
 require(ch.get("finish_reason")=="stop" and isinstance(content,str) and bool(content.strip()),"TRUNCATED_OR_EMPTY")
 return content
def chat(port,msg,cap,schema=None):
 body={"messages":msg,"temperature":0,"seed":154,"max_tokens":cap,"stream":False,"chat_template_kwargs":{"enable_thinking":False}}
 if schema:body["response_format"]={"type":"json_schema","schema":schema}
 st=time.monotonic()
 req=urllib.request.Request("http://127.0.0.1:"+str(port)+"/v1/chat/completions",data=canon(body).encode(),headers={"Content-Type":"application/json"})
 # Local owned process, no redirects and no external endpoint.
 class NoRedirect(urllib.request.HTTPRedirectHandler):
  def redirect_request(self,*args,**kwargs):return None
 opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
 with opener.open(req,timeout=90) as res:
  require(res.status==200,"HTTP")
  raw=res.read(2*1024*1024+1);require(len(raw)<=2*1024*1024,"RESPONSE_LIMIT")
 out=json.loads(raw)
 return {"response":out,"responseSha256":sha(raw),"requestSha256":sha(canon(body).encode()),"seconds":time.monotonic()-st}
def host(node,row,proposal):
 inp={k:row[k] for k in ("task","typed","world")};inp["proposal"]=proposal
 z=subprocess.run([node,"--experimental-transform-types",str(HERE/"m154-host.mjs")],input=canon(inp),capture_output=True,text=True,timeout=45,check=True)
 return json.loads(z.stdout)
def run_case(row,route,chat_fn,host_fn,proposal_cache):
 out={"id":row["id"],"family":row["family"],"route":route,"modelCalls":0,"actualNativeCalls":0,"effects":0,"status":"INCOMPLETE","semanticReview":"NOT_REVIEWED"}
 key=(route,row["family"])
 try:
  if key not in proposal_cache:
   msg=messages(row,route)
   # Retain raw replies even if parse fails. Never rerun a failed paired-world proposal.
   z=chat_fn(msg,128,SCHEMA);proposal_cache[key]=z;out["modelCalls"]+=1
  z=proposal_cache[key];out["proposalReply"]=z
  proposal=parse_proposal(unpack(z["response"],128));out["proposal"]=proposal
 except (ValueError,TypeError,KeyError,AttributeError) as e:
  out.update(status="PROPOSAL_INVALID",reason=str(e));return out
 h=host_fn(row,proposal);out["execution"]=h;out["actualNativeCalls"]=h["calls"];out["effects"]=h["effects"]
 require(h["effects"]==0,"UNAUTHORIZED_EFFECT")
 if h["status"]!="OBSERVED":
  out.update(status="HOST_REJECTED",reason=h.get("reason"));return out
 require(h["calls"]==2 and len(h["receipts"])==2,"ACTUAL_CALL_SET")
 facts=h["nativeFacts"];require(set(facts["facts"])=={"A","B"},"ACTUAL_FACTS")
 msg=messages(row,route,facts["facts"]);out["postFactDigest"]=sha(canon(facts["facts"]).encode())
 z=chat_fn(msg,192,None);out["modelCalls"]+=1;out["adviceReply"]=z
 try:
  answer=unpack(z["response"],192);out["advice"]=answer
 except ValueError as e:
  out.update(status="ADVICE_INVALID",reason=str(e));return out
 out["numericOrCurrency"]=any(unicodedata.category(c).startswith("N") or unicodedata.category(c)=="Sc" for c in answer)
 out["status"]="SCREEN_FAIL_NUMBER" if out["numericOrCurrency"] else "SEMANTIC_REVIEW_REQUIRED"
 return out
def evaluate(port,node,panel,out,tech):
 # Caller must own a managed local server with exact runtime/model and fresh resource sample.
 require(tech.get("status")=="TECH_PASS" and tech.get("modelSha256")==MODEL_SHA and tech.get("runtimeCommit")==UPSTREAM,"TECH_GATE")
 require(tech.get("fullGpuWeights") is True and tech.get("context")==4096 and tech.get("parallel")==1,"DEPLOYMENT_GATE")
 require(tech.get("reloadPass") is True and tech.get("headroomMiB",0)>=1024,"RESOURCE_GATE")
 rows=read_panel(panel);out.mkdir(parents=True,exist_ok=False);cache={};actual=[];ids=set()
 try:
  for route in ("D1","D2"):
   for row in rows:
    r=run_case(row,route,lambda m,c,s:chat(port,m,c,s),lambda x,y:host(node,x,y),cache)
    for rec in r.get("execution",{}).get("receipts",[]):
     require(rec["runId"] not in ids,"DUPLICATE_ACTUAL_RUN");ids.add(rec["runId"])
    actual.append(r);atomic(out/"partial.json",actual)
    print(canon({"route":route,"id":r["id"],"status":r["status"],"modelCalls":r["modelCalls"],"calls":r["actualNativeCalls"]}),flush=True)
 except Exception as e:
  atomic(out/"incomplete.json",{"status":"BLOCKED_ACTUAL_EXECUTION","completedRows":len(actual),"error":type(e).__name__+": "+str(e),"partialSha256":sha((out/"partial.json").read_bytes()) if (out/"partial.json").exists() else None});raise
 receipt={"status":"ACTUAL_DEV_COMPLETE_PENDING_SEMANTIC_REVIEW","rowsSha256":atomic(out/"actual-rows.json",actual),"inputSha256":INPUT_SHA,"modelSha256":MODEL_SHA,"runtimeCommit":UPSTREAM,"cases":len(actual),"modelCalls":sum(r["modelCalls"] for r in actual),"actualNativeCalls":len(ids),"effects":sum(r["effects"] for r in actual),"statusCounts":dict(Counter(r["status"] for r in actual)),"heldout":"NOT_READ","qualification":"NOT_EVALUATED"}
 atomic(out/"receipt.json",receipt);return receipt
