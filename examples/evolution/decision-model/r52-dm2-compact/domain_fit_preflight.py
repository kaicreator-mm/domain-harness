"""Exact train-only CPU preflight, no base weights or cal/dev data."""
import argparse, collections, json, pathlib, torch
from tokenizers import Tokenizer
from domain_fit_m128 import load_recipe_rows, weighted_schedule, encode_exact, prior, RECIPE_SHA
from fit_runner import ResidualAdapter
p=argparse.ArgumentParser();p.add_argument("--tokenizer",type=pathlib.Path,required=True);a=p.parse_args()
recipe,rows=load_recipe_rows();assert prior.sha(a.tokenizer)==recipe["base"]["pins"]["tokenizer.json"]
tok=Tokenizer.from_file(str(a.tokenizer))
groups,freq,weights,schedule=weighted_schedule(rows)
audits=[]
for r in rows:
 x,y,v=encode_exact(tok,r);audits.append({"id":r["id"],**v})
assert len(audits)==120
for ep in [1,2]:
 assert collections.Counter(i for e,b in schedule if e==ep for i in b)=={i:1 for i in range(120)}
assert len(schedule)==60 and all(len(b)==4 for _,b in schedule)
totals={g:sum(w for gg,w in zip(groups,weights) if gg==g) for g in freq};assert max(totals.values())-min(totals.values())<1e-9
# Same weighting and per-row CE as real fit; variable lengths, microbatch backward vs joint graph.
torch.manual_seed(127);torch.set_num_threads(1)
ad=ResidualAdapter(12,8).double();head=torch.nn.Linear(12,17,bias=False).double();head.requires_grad_(False)
data=[(torch.randn(n,12,dtype=torch.float64),torch.randint(0,17,(n,))) for n in [2,3,5,7]]
batch=schedule[0][1]
def loss(i):return torch.nn.functional.cross_entropy(head(ad(data[i][0])),data[i][1])*weights[batch[i]]/4
sum(loss(i) for i in range(4)).backward();ref=[p.grad.clone() for p in ad.parameters()]
ad.zero_grad(set_to_none=True)
for i in range(4):loss(i).backward()
delta=max(float((p.grad-r).abs().max()) for p,r in zip(ad.parameters(),ref));assert delta<1e-12
assert all(p.grad is None for p in head.parameters())
print(json.dumps({"status":"ACTUAL_TRAIN_ONLY_PREFLIGHT_PASS_NO_DOMAIN_FIT","recipeSha256":RECIPE_SHA,"rows":len(rows),"families":len({r["family"] for r in rows}),"groups":[{"stage":g[0],"focus":g[1],"count":freq[g],"weightSum":totals[g]} for g in freq],"updatesPlanned":len(schedule),"rowExposuresPlanned":240,"maxTokens":max(v["promptTokens"]+v["targetTokens"] for v in audits),"promptTokens":sum(v["promptTokens"] for v in audits),"targetTokens":sum(v["targetTokens"] for v in audits),"exactTargetRoundtrip":120,"microbatchGradientMaxAbs":delta,"encodingAudit":audits,"schedule":[{"epoch":e,"ids":[rows[i]["id"] for i in b]} for e,b in schedule],"actualDomainUpdates":0,"heldout":"NOT_READ","calDevTraining":0}))
