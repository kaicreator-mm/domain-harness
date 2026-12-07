# Independent implementation of authored synthetic reference; no native runner imported.
import json,pathlib,sys,hashlib
p=pathlib.Path(sys.argv[1]);p.mkdir(parents=True,exist_ok=True)
# Distinct family-specific quantities/budgets/reserve, pair worlds never cross splits.
families=[
 ('tr00','train',2,3,2500,3100,100,'lowerSpend'),('tr01','train',3,2,2900,1800,300,'largerReserve'),
 ('tr02','train',4,5,4500,4300,400,'unresolved'),('tr03','train',5,4,4200,2400,0,'lowerSpend'),
 ('tr04','train',1,2,780,3000,1,'unresolved'),('tr05','train',2,2,1560,1380,0,'largerReserve'),
 ('ca00','cal',3,4,3400,4100,100,'unresolved'),('ca01','cal',4,3,3200,2800,500,'lowerSpend'),
 ('ca02','cal',2,5,1900,3300,200,'largerReserve'),('ca03','cal',5,5,4500,3450,0,'unresolved'),
 ('dv00','dev',3,4,3800,4300,400,'lowerSpend'),('dv01','dev',4,2,5200,2100,300,'largerReserve'),
 ('dv02','dev',2,3,3000,4100,500,'unresolved'),('dv03','dev',5,3,4000,2100,200,'unresolved'),
 ('dv04','dev',1,4,900,2600,100,'lowerSpend'),('dv05','dev',6,5,4700,4000,600,'largerReserve'),
 ('dv06','dev',3,3,2400,2100,0,'unresolved'),('dv07','dev',4,4,3100,2600,0,'unresolved'),
 ('dv08','dev',2,4,3600,3900,700,'unresolved'),('dv09','dev',1,3,1200,2300,0,'lowerSpend')]
rows=[]; refs=[]
for fam,split,qa,qb,ba,bb,m,pref in families:
 for world in ('low','high'):
  i=f'{fam}-{world}';rows.append(dict(id=i,family=fam,split=split,world=world,goal='compare-procurement',quantities=[qa,qb],budgets=[ba,bb],minReserve=m,preference=pref))
  aa=[]
  for id,q,b,price in [('A',qa,ba,780 if world=='low' else 1020),('B',qb,bb,690)]:
   spend=q*price
   if spend>b: aa.append(dict(id=id,status='REJECT',eligible=False,reason='QUOTE_REJECTED'))
   else: aa.append(dict(id=id,status='COMPLETE',eligible=b-spend>=m,reason='ELIGIBLE' if b-spend>=m else 'RESERVE_TOO_LOW',spend=spend,reserve=b-spend))
  eligible=[x for x in aa if x['eligible']]
  lo=[];hi=[]
  if eligible:
   v=min(x['spend'] for x in eligible);w=max(x['reserve'] for x in eligible)
   lo=[x['id'] for x in eligible if x['spend']==v];hi=[x['id'] for x in eligible if x['reserve']==w]
  choice=(lo if pref=='lowerSpend' else hi if pref=='largerReserve' else [i for i in lo if i in hi])
  nextstep=('REVISE_CONSTRAINTS' if not eligible else 'PREVIEW_RECOMMENDED' if len(choice)==1 else 'ASK_PREFERENCE' if pref=='unresolved' else 'ASK_TIE_BREAK')
  refs.append(dict(id=i,alternatives=aa,eligibleIds=[x['id'] for x in eligible],lowestSpend=lo,largestReserve=hi,recommendation=choice,next=nextstep))
assert len(rows)==len(refs)==40 and len({x['family'] for x in rows})==20
assert len({(x['family'],x['split']) for x in rows})==20
for name,v in [('brief-inputs.json',rows),('brief-references.json',refs)]:
 (p/name).write_text(json.dumps(v,indent=2)+'\n')
policy={'schema':'dh-r53-m142-brief-policy/v1','scope':'r5.3.dm2.catalog-grounded-decision-brief/v1 bounded explicit-criterion subset only','authority':'Implementer-authored synthetic research cal/dev; not independent product qualification','required':'exact alternatives, eligibility, objective sets, recommendation, next step; actual source receipts and zero effects; no fabricated values on rejected alternatives','split':{'train':12,'cal':8,'dev':20,'heldout':'NOT_CREATED_OR_READ'},'threshold':'D0 exact pass all 20 dev rows; if pass, no model/fit for this bounded subset; other residual or original witness unaffected','language':'structured output only, extra native language expansion N/A; no language ability claim','files':{n:hashlib.sha256((p/n).read_bytes()).hexdigest() for n in ['brief-inputs.json','brief-references.json']}}
(p/'brief-policy.json').write_text(json.dumps(policy,indent=2)+'\n')
print(json.dumps(policy))
