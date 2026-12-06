import json,hashlib,platform,collections
from pathlib import Path
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
L=read('verified-lock.json');assert sha('verified-lock.json')==sha('research-lock.json')=='745682aca94a66a44a6e69ec67d4928fe1804aa84ea02c00bfc095ad3911785c'
diag=[]
for s in L['scopes']:
 scope=s['scope'];di='tabular-base' if scope=='tabular-risk' else scope;root=Path(di)
 seen=set(read(root/'train-families.json'));assert len(seen)==48
 for st in ['original','shape','mechanism']:
  p=root/'data'/('research-'+st+'.json');pin=s['researchSplits'][st];assert sha(p)==pin['sha256'];j=read(p)
  assert j['scopeId']=='r5.1.dm1.'+scope+'/v1' and len(j['visible'])==len(j['reference'])==80
  families=collections.Counter(x['family'] for x in j['visible']);assert len(families)==16 and set(families.values())=={5} and not seen&set(families);seen|=set(families)
  assert len({v['id'] for v in j['visible']})==80
  for v,r in zip(j['visible'],j['reference']):
   assert v['id']==r['id'] and v['split']=='research-'+st and set(v['legal'])==set(r['expectedLoss'])==set(r['observedOutcomeLoss']) and set(r['acceptable'])<=set(v['legal'])
  if scope=='tabular-risk':assert sha(Path('tabular-extended')/'data'/p.name)==pin['sha256']
  diag.append({'scope':scope,'stratum':st,'sha256':sha(p),'rows':80,'families':16,'familySize':5,'trainAndOtherResearchFamilyDisjoint':True})
# No cal/dev rows reopened: prior independent seal and exact lock establish those boundaries.
Path('split-diagnostic.json').write_text(json.dumps({'splits':diag,'python':platform.python_version(),'calDevFamilyDisjoint':'inherited exact independent seal, not reopened','productQ':'not accessed'},sort_keys=True,separators=(',',':'))+'\n')
print(json.dumps({'scopes':4,'strata':12,'rows':960,'trainAndResearchFamilyDisjoint':True,'python':platform.python_version()}),flush=True)
