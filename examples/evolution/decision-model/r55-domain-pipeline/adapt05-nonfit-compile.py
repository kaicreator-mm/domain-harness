"""Fixed train-pool diagnostic, excluding the fit groups and their seed namespaces."""
import pathlib,json,hashlib,collections
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
def sha(n):return hashlib.sha256((h/n).read_bytes()).hexdigest()
t=read('adapt04-sealed/train-supervision.json')['rows']
f=read('adapt04-sealed/pilot-train-supervision.json')['rows']
a=read('adapt05-atomic-weighted-supervision.json')['rows']
assert len(t)==64 and len(f)==8 and len(a)==1920
fitGroups={r['group'] for r in f};fitNamespaces={g.split(':')[0] for g in fitGroups}
picked=[]
for recipe in sorted({r['recipe'] for r in t}):
 groups=sorted({r['group'] for r in t if r['recipe']==recipe and r['group'].split(':')[0] not in fitNamespaces})
 assert groups;picked.append(groups[0])
assert len(picked)==2 and not set(picked)&fitGroups
selected=[r for r in a if r['group'] in picked];assert len(selected)==240
assert len({r['sourceId'] for r in selected})==8
rows=[{k:r[k] for k in ['id','sourceId','taskDigest','group','spanIndex','claimIndex','request']} for r in selected]
refs=[{k:r[k] for k in ['id','sourceId','taskDigest','group','spanIndex','claimIndex','label']} for r in selected]
for n,x in [('adapt05-nonfit-visible.json',{'rows':rows,'scope':'TRAIN_POOL_NONFIT_DIAGNOSTIC','referenceAccess':'NONE','groups':picked}),('adapt05-nonfit-reference.json',{'rows':refs,'scope':'TRAIN_POOL_KNOWN_LABELS_NOT_INDEPENDENT'})]:
 (h/n).write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n')
print('groups',picked,'counts',dict(collections.Counter(r['label'] for r in refs)))
