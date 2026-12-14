"""Build exact private research-only author pilot; no heldout or prior scorer."""
import hashlib,json,pathlib,unicodedata
from train import checked_pack,queue,sha
p=pathlib.Path(__file__).resolve().parent
a=json.loads((p/'intent-train-author-expanded.json').read_bytes())
b=json.loads((p.parent/'intent-pilot-author.json').read_bytes())
system='Classify the requested inventory information, not the inventory facts. Return JSON with focus (a list from availability, partial_quantity, shortfall, reservation_authority, stock_evidence, policy_evidence), or ask=true and empty focus when the request cannot be resolved. Never predict stock, permission consumption, reservation or executable action.'
foci=['availability','partial_quantity','shortfall','reservation_authority','stock_evidence','policy_evidence']
def h(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def encode(r,split):
    target={'ask':bool(r.get('ask',False)),'focus':[f for f in foci if f in r['focus']]}
    return {'id':r['id'],'family':r['group']+'-'+r['language'],'group':r['group'],'split':split,'messages':[{'role':'system','content':system},{'role':'user','content':r['question']},{'role':'assistant','content':json.dumps(target,separators=(',',':'))}],'sourceSHA256':h(r),'annotationSHA256':h(target)}
train=[encode(r,'train') for r in a['train']];dev=[encode(r,'dev') for r in b['dev']]
norm=lambda s:' '.join(unicodedata.normalize('NFKC',s).casefold().split())
assert len(train)==128 and len(dev)==8
assert not ({r['group'] for r in train}&{r['group'] for r in dev})
assert len({norm(r['messages'][1]['content']) for r in train+dev})==136
# GROUP_SPLIT_VERIFIED is the actual by-construction exact group-ID check only.
# This private author-diagnostic fit is explicitly approved; no claim of blind
# evaluation or independently established semantic disjointness.
pack={'schema':'dh-r56-gpu-train-pack/v1','packId':'inventory-intent-train','admission':'RESEARCH_FIT_APPROVED','rights':'RESEARCH_TRAIN_ALLOWED','lineage':'GROUP_SPLIT_VERIFIED','scopeReceipt':'#1857/7631662795','scope':'AUTHOR_SYNTHETIC_PILOT_ONLY','lineageLimits':'Exact authored group IDs and normalized question nonoverlap only; no independent semantic split certification','rows':train}
for n,x in [('author-pilot-pack.json',pack),('author-pilot-dev.json',{'scope':'AUTHOR_DIAGNOSTIC_NOT_INDEPENDENT','rows':dev})]:
    with (p/n).open('w') as f:json.dump(x,f,ensure_ascii=False,indent=2);f.write('\n')
assert len(checked_pack(p/'author-pilot-pack.json',sha(p/'author-pilot-pack.json'),queue()['stages'][0]))==128
print('PACK_SHA256='+sha(p/'author-pilot-pack.json'))
print('DEV_SHA256='+sha(p/'author-pilot-dev.json'))
