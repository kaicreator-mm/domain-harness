"""Fixed balanced train-only subset, separate from the frozen full GPU protocol."""
import pathlib,json,hashlib,collections
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
def sha(n):return hashlib.sha256((h/n).read_bytes()).hexdigest()
p=read('adapt09-tristate-protocol.json');assert sha('adapt09-tristate-reference.json')==p['referenceSHA256']
assert sha('adapt09-tristate-visible.json')==p['pins']['adapt09-tristate-visible.json']
ref=read('adapt09-tristate-reference.json')['rows'];src=read('adapt09-tristate-visible.json')['rows']
pairs=collections.defaultdict(list)
for r in ref:pairs[r['pair']].append(r)
chosen=[]
# Each family: 2 SINGLE,1 BOTH,1 NONE,2 AMBIGUOUS pairs; 6 coordinates per language.
# Pick the same fixed role/variant pattern across folds, alternating language for BOTH/NONE.
for i in range(3):
 for m,choices in enumerate([['en-0','zh-1'],['en-0' if i%2==0 else 'zh-0'],['zh-1' if i%2==0 else 'en-1'],['en-1','zh-2']]):
  for suffix in choices:
   k=f'tristate09-fit-{i}-{m}-{suffix}';assert len(pairs[k])==2;chosen.extend(pairs[k])
ids={r['id'] for r in chosen};assert len(ids)==36
assert collections.Counter(r['relevance'] for r in chosen)==dict.fromkeys(['RELATED','UNRELATED','UNKNOWN'],12)
assert len({r['group'] for r in chosen})==12
rows=[r for r in src if r['coordinate'] in ids];assert len(rows)==72
for n,o in [('adapt09-cpu-visible.json',{'scope':'TRAIN_ONLY_CPU_PREFIX_DIAGNOSTIC','referenceAccess':'NONE','rows':rows}),('adapt09-cpu-reference.json',{'scope':'TRAIN_ONLY','rows':sorted(chosen,key=lambda r:r['id'])})]:
 (h/n).write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
print('SUBSET',len(ids),len(rows),collections.Counter(r['language'] for r in chosen))
