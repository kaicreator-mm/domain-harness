"""Mechanical input/budget contract for the pinned MiniCPM5 recipe; not an authority grant."""
import hashlib,json,math,re
from collections import Counter
from pathlib import Path
from recipe_admission import decide
from semantic_recipe import alternatives
def require(ok,code):
 if not ok:raise ValueError(code)
def sha(path):
 h=hashlib.sha256()
 with Path(path).open("rb") as f:
  for b in iter(lambda:f.read(8*1024*1024),b""):h.update(b)
 return h.hexdigest()
def is_sha(s):return isinstance(s,str) and re.fullmatch("[0-9a-f]{64}",s) is not None
def validate_config(c):
 require(c.get("mode") in ("TRAIN","REPLAY_ONLY"),"MODE")
 if c["mode"]=="TRAIN":require(decide(c["scope"])["train"],"SCOPE_NOT_ADMITTED")
 else:require(c.get("historicalReplay") is True and is_sha(c.get("historicalReceiptSHA256")),"HISTORICAL_REPLAY_PIN")
 require(type(c.get("seed")) is int and 0<=c["seed"]<2**32,"SEED")
 require(type(c.get("steps")) is int and 1<=c["steps"]<=3,"STEPS")
 require(type(c.get("pairSize")) is int and 1<=c["pairSize"]<=8,"PAIR_SIZE")
 require(all(type(c[k]) in (float,int) and math.isfinite(c[k]) and 0<c[k]<=limit for k,limit in (("aStep",.04),("bStep",.3))),"STEP_BUDGET")
 b=c["backtracking"];require(isinstance(b,list) and 1<=len(b)<=4 and all(type(v) in (int,float) and math.isfinite(v) and 0<v<=1 for v in b) and b[0]==1 and all(x>y for x,y in zip(b,b[1:])),"BACKTRACK")
 fields=c["fields"];require(isinstance(fields,dict) and 1<=len(fields)<=4 and all(isinstance(k,str) and k and isinstance(v,list) and 2<=len(v)<=8 and all(isinstance(x,str) and x for x in v) and len(set(v))==len(v) for k,v in fields.items()),"FIELDS")
 require(1+sum(len(v)-1 for v in fields.values())<=16,"BRANCH_BUDGET")
 require(set(c["counts"])==set(c["splitPins"])=={"train","cal"},"SPLIT")
 for k in ("train","cal"):
  n=c["counts"][k];v=c["splitPins"][k];require(type(n) is int and 1<=n<=64 and n%c["pairSize"]==0,"COUNT")
  require(is_sha(v["inputSHA256"]) and isinstance(v["families"],list) and v["families"] and all(isinstance(f,str) and f for f in v["families"]) and len(set(v["families"]))==len(v["families"]),"PANEL_PIN")
 require(not(set(c["splitPins"]["train"]["families"])&set(c["splitPins"]["cal"]["families"])),"FAMILY_OVERLAP")
 require(is_sha(c["captureSHA256"]),"CAPTURE_PIN")
 return c
def load_panel(path,split,c):
 validate_config(c);require(split in ("train","cal"),"SPLIT")
 require(sha(path)==c["splitPins"][split]["inputSHA256"],"INPUT_PIN")
 rows=json.loads(Path(path).read_text());require(isinstance(rows,list) and len(rows)==c["counts"][split],"ROW_COUNT")
 ids=set();pair=Counter();families=set();pair_family={}
 for x in rows:
  require(x["split"]==split and x["effects"]==0 and type(x["effects"]) is int and is_sha(x["sourceReceipt"]),"SOURCE")
  id=x["id"];require(isinstance(id,str) and re.fullmatch("[a-z0-9-]+",id) is not None and id not in ids,"ROW_ID");ids.add(id)
  require(isinstance(x["family"],str) and x["family"] and isinstance(x["pair"],str) and x["pair"],"ROW_GROUP")
  families.add(x["family"]);pair[x["pair"]]+=1
  require(pair_family.setdefault(x["pair"],x["family"])==x["family"],"PAIR_CROSSES_FAMILY")
  msg=x["messages"];require(isinstance(msg,list) and [m.get("role") for m in msg]==["system","user"] and all(isinstance(m.get("content"),str) and m["content"] for m in msg),"MESSAGE")
  require(set(x["target"])==set(c["fields"]) and all(x["target"][k] in v for k,v in c["fields"].items()),"TARGET")
 require(families==set(c["splitPins"][split]["families"]) and all(v==c["pairSize"] for v in pair.values()),"GROUP_COUNT")
 return rows
def verify_panels(inp,c):
 require(not (inp/"dev-meta.json").exists() and not (inp/"dev.json").exists(),"DEV_PRESENT")
 require(sha(inp/"capture")==c["captureSHA256"],"CAPTURE_PIN")
 a=load_panel(inp/"train.json","train",c);b=load_panel(inp/"cal.json","cal",c)
 require(not({x["id"] for x in a}&{x["id"] for x in b}) and not({x["pair"] for x in a}&{x["pair"] for x in b}),"IDENTITY_OVERLAP")
 require(not({json.dumps(x["messages"],sort_keys=True,ensure_ascii=False) for x in a}&{json.dumps(x["messages"],sort_keys=True,ensure_ascii=False) for x in b}),"EXACT_PROMPT_OVERLAP")
 for split,rows in (("train",a),("cal",b)):
  actual=json.loads((inp/(split+"-meta.json")).read_text())
  expected=[{"id":x["id"],"target":x["target"],"pair":x["pair"],"branches":[{"id":x["id"]+"-b"+str(i),"value":v,"gold":i==0} for i,v in enumerate(alternatives(x["target"],c["fields"]))]} for x in rows]
  require(actual==expected,"META_PIN")
 return a,b
