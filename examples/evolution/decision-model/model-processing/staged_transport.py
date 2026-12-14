"""E65 transport kernel for an already-owned loopback session. No load/lease/dispatch authority."""
import hashlib,json,pathlib,time,urllib.request
from native_execution import canonical,opener,require,token_contract,validate_response
from m154_runtime import atomic as save

MAX_BYTES=2*1024*1024
def digest_bytes(b):return hashlib.sha256(b).hexdigest()
def exact(x,keys):return type(x) is dict and set(x)==set(keys)
def parse(raw):
 def unique(pairs):
  d={}
  for k,v in pairs:
   require(k not in d,"DUPLICATE_ENVELOPE_KEY");d[k]=v
  return d
 return json.loads(raw,object_pairs_hook=unique,parse_constant=lambda _:(_ for _ in ()).throw(ValueError("NONFINITE")))
class StageExchange:
 """Controller supplies endpoint and profile; cannot authorize, launch or retry a model session."""
 def __init__(self,port,profile,context,out,max_tokens,wall_seconds):
  require(type(port) is int and 0<port<65536,"PORT")
  require(type(context) is int and context>0 and type(max_tokens) is int and 0<max_tokens<=512,"BUDGET")
  require(type(wall_seconds) in (int,float) and 0<wall_seconds<=30,"WALL_BUDGET")
  require(type(profile["bos"]) is int and type(profile["autoBos"]) is bool,"PROFILE")
  self.port=port;self.bos=profile["bos"];self.auto_bos=profile["autoBos"];self.context=context;self.out=pathlib.Path(out);self.max_tokens=max_tokens;self.wall_seconds=wall_seconds
  self.out.mkdir();self.stages=0;self.generation_attempts=0;self.failed=False
 def exchange(self,stage,request):
  require(not self.failed and self.stages<2 and stage==("PROPOSE" if self.stages==0 else "DRAFT"),"STAGE_ORDER_OR_TERMINAL")
  self.stages+=1;path=self.out/stage;path.mkdir();started=time.monotonic();deadline=started+self.wall_seconds
  receipt={"stage":stage,"generationAttempted":False,"qualification":"NOT_QUALIFIED","authority":"NONE"}
  def remaining():
   t=deadline-time.monotonic();require(t>0,"STAGE_DEADLINE");return t
  def call(route,body,filename):
   q=urllib.request.Request(f"http://127.0.0.1:{self.port}"+route,data=canonical(body),headers={"Content-Type":"application/json"})
   with opener.open(q,timeout=remaining()) as resp:
    raw=resp.read(MAX_BYTES+1)
   # Preserve bounded original bytes even on JSON or usage failure; never repair.
   (path/filename).write_bytes(raw)
   receipt.setdefault("responseSHA256",{})[filename]=digest_bytes(raw)
   remaining();require(len(raw)<=MAX_BYTES,"HTTP_SIZE")
   return parse(raw)
  try:
   require(exact(request,["messages","temperature","seed","max_tokens","stream","chat_template_kwargs"]),"REQUEST_FIELDS")
   m=request["messages"];require(type(m) is list and len(m)==1 and exact(m[0],["role","content"]) and m[0]["role"]=="user" and type(m[0]["content"]) is str and 0<len(m[0]["content"].encode())<=65536,"REQUEST_MESSAGE")
   n=request["max_tokens"];require(type(n) is int and 0<n<=self.max_tokens and request["stream"] is False and type(request["temperature"]) in (int,float) and request["temperature"]==0 and type(request["seed"]) is int and request["seed"]==154 and request["chat_template_kwargs"]=={"enable_thinking":False},"REQUEST_POLICY")
   save(path/"request.json",request);receipt["requestSHA256"]=digest_bytes(canonical(request))
   rendered=call("/apply-template",{"messages":m,"add_generation_prompt":True,"chat_template_kwargs":request["chat_template_kwargs"]},"template.raw")["prompt"]
   require(type(rendered) is str and rendered,"TEMPLATE")
   bare=call("/tokenize",{"content":rendered,"add_special":False,"parse_special":True},"bare.raw")["tokens"]
   auto=call("/tokenize",{"content":rendered,"add_special":True,"parse_special":True},"auto.raw")["tokens"]
   token_contract(auto,bare,self.bos,self.auto_bos);require(len(auto)+n<=self.context,"CONTEXT_BUDGET")
   receipt["promptTokens"]=len(auto);remaining();self.generation_attempts+=1;receipt["generationAttempted"]=True
   save(path/"attempt.json",receipt)
   response=call("/v1/chat/completions",request,"response.raw")
   usage,_=validate_response(response,auto,n,self.context)
   require(type(usage.get("total_tokens")) is int and usage["total_tokens"]==usage["prompt_tokens"]+usage["completion_tokens"],"TOTAL_TOKENS")
   remaining();receipt.update(status="TRANSPORT_RESPONSE_ACCEPTED",usage=usage)
   return response
  except Exception as e:
   self.failed=True;receipt.update(status="TRANSPORT_REJECTED",error=type(e).__name__+": "+str(e));raise
  finally:
   receipt["wallSeconds"]=time.monotonic()-started;save(path/"receipt.json",receipt)
