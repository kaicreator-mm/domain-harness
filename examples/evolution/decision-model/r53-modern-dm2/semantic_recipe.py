"""Reusable enum-valued semantic recipe. No model load, I/O or authority on import."""
import json
import numpy as np
import torch
from torch.nn import functional as F

def alternatives(gold, fields):
 assert set(gold)==set(fields) and fields
 for k,vs in fields.items():
  assert isinstance(vs,list) and len(vs)>=2 and len(set(vs))==len(vs) and gold[k] in vs
 out=[dict(gold)]
 for k,vs in fields.items():
  for v in vs:
   if v!=gold[k]:out.append({**gold,k:v})
 assert len(out)==1+sum(len(v)-1 for v in fields.values())
 return out

def variable_spans(tokens):
 assert len(tokens)>=2 and all(t for t in tokens) and len({tuple(t) for t in tokens})==len(tokens)
 n=min(map(len,tokens));start=0
 while start<n and len({t[start] for t in tokens})==1:start+=1
 end=0
 while end<n-start and len({t[-1-end] for t in tokens})==1:end+=1
 if not(start<n and end>=1):raise ValueError("NO_SHARED_TERMINAL_BOUNDARY")
 return [list(range(start,len(t)-end+1)) for t in tokens]

def selection(meta, targets):
 gold=meta["branches"][0];assert gold["gold"] and gold["value"]==meta["target"]
 fields=meta["target"];branches=meta["branches"]
 assert len({b["id"] for b in branches})==len(branches)==len(targets)
 assert set(targets)=={b["id"] for b in branches}
 assert all(set(b["value"])==set(fields) for b in branches)
 assert all(not b["gold"] and sum(b["value"][k]!=gold["value"][k] for k in fields)==1 for b in branches[1:])
 assert len({json.dumps(b["value"],sort_keys=True) for b in branches})==len(branches)
 groups={};spans={b["id"]:{} for b in branches}
 for field in sorted(fields):
  bs=[b for b in branches if all(b["value"][k]==gold["value"][k] for k in fields if k!=field)]
  assert len(bs)>=2 and bs[0]["gold"]
  ids=[b["id"] for b in bs];groups[field]=ids
  for id,ix in zip(ids,variable_spans([targets[id] for id in ids])):spans[id][field]=ix
 result={}
 for b in branches:
  id=b["id"];n=len(targets[id]);original=spans[id];assert original
  keep=list(range(n)) if b["gold"] else sorted(set(i for ix in original.values() for i in ix))
  mapping={v:i for i,v in enumerate(keep)}
  result[id]={"originalSpans":original,"keep":keep,"spans":{k:[mapping[i] for i in ix] for k,ix in original.items()},"fullN":n,"n":len(keep)}
 return groups,result

def branch_scores(row, logits):
 res={};by={b["id"]:b for b in row["branches"]}
 for field,ids in row["groups"].items():
  scores=[]
  for id in ids:
   b=by[id];ix=b["spans"][field];scores.append(-F.cross_entropy(logits[id][ix],b["target"][ix],reduction="sum"))
  res[field]=torch.stack(scores)
 return res

def branch_objective(scores):
 assert scores
 return sum(F.cross_entropy(v[None],torch.zeros(1,dtype=torch.long)) for v in scores.values())/len(scores)

def centered_change(prev,now):
 vals=[];assert len(prev["rows"])==len(now["rows"])
 for a,b in zip(prev["rows"],now["rows"]):
  assert a["id"]==b["id"] and set(a["fields"])==set(b["fields"])
  for k in a["fields"]:
   d=np.array(b["fields"][k]["scores"])-np.array(a["fields"][k]["scores"]);d-=d.mean();vals.extend(d.tolist())
 assert vals
 return {"rms":float(np.sqrt(np.mean(np.square(vals)))),"max":float(np.max(np.abs(vals)))}

def train_gate(prev,m,slack=.02):
 return m["loss"]<prev["loss"]-1e-5 and all(m[k]>=prev[k] for k in ("correct","joint","paired")) and m["goldCE"]<=prev["goldCE"]+slack

def cal_gate(base,m,slack=.02):
 return m["loss"]<=base["loss"]+slack and m["goldCE"]<=base["goldCE"]+slack and all(m[k]>=base[k] for k in ("correct","joint","paired"))
