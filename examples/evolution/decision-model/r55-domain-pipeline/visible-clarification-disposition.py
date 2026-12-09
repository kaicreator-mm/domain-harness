"""Compare visible action candidates with existing actual native receipts, not automatic truth."""
import json,pathlib,sys,collections
from gemini_intake import strict,sha,require
here=pathlib.Path(__file__).parent
read=lambda p:strict(p.read_bytes())
quality=read(here/'train-corpus-visible-quality.json')
require(quality['auditedCases']==14400,'QUALITY')
result=[];risk=[]
for i,root in enumerate(map(pathlib.Path,sys.argv[1:]),4):
 require(sha((root/'manifest.json').read_bytes())==quality['rootSHA256s'][i-4],'ROOT')
 for d in ['repair-quote','air-quality','education-learning']:
  p=root/d;m=read(p/'manifest.json')
  for n in ['inputs.json','decision-supervision.json','references.json']:
   b=(p/n).read_bytes();require(sha(b)==m['files'][n]['sha256'] and len(b)==m['files'][n]['bytes'],'PAYLOAD')
  native=read(here/f'gemini-b00{i}-native-{d}.json')
  require(native['manifestSHA256']==sha((p/'manifest.json').read_bytes()),'NATIVE')
  rows={x['id']:x for x in read(p/'inputs.json')};labels={x['id']:x for x in read(p/'decision-supervision.json')};refs={x['id']:x for x in read(p/'references.json')};out={x['id']:x for x in native['outcomes']}
  require(set(rows)==set(labels)==set(refs)==set(out),'ROW_BIND')
  counts=collections.Counter()
  for id,row in rows.items():
   label=labels[id];a=out[id];require(a['comparison']=='MATCH' and row['split']=='train','MATCH')
   actual=a['actualResult'];require(actual['status']==refs[id]['expectedStatus'],'STATUS')
   action=label['allowedToolOrRequestSelection']['action'];counts[(action,actual['status'])]+=1
   if action=='ASK' and actual['status']!='ASK':
    risk.append({'batch':i,'domain':d,'id':id,'family':row['family'],'nativeStatus':actual['status'],'labelAction':action,'disposition':'REVIEW_SEPARATE_PREVIEW_CLARIFICATION_FROM_NATIVE_STATUS'})
  result.append({'batch':i,'domain':d,'cases':len(rows),'counts':[{'labelAction':a,'nativeStatus':s,'count':n} for (a,s),n in sorted(counts.items())]})
total=collections.Counter()
for x in result:
 for y in x['counts']:total[(y['labelAction'],y['nativeStatus'])]+=y['count']
out={'schema':'dh-r55-visible-clarification-disposition/v1','status':'ACTUAL_SOURCE_BOUND_RISK_TRIAGE_NOT_QUALIFIED','cases':sum(x['cases'] for x in result),'askLabels':sum(n for (a,s),n in total.items() if a=='ASK'),'askLabelNativeNonAsk':len(risk),'riskCases':risk,'results':result,'counts':[{'labelAction':a,'nativeStatus':s,'count':n} for (a,s),n in sorted(total.items())],'limitations':'Pre-call semantic clarification may legitimately differ from native status. These are candidate risks, not automatic label failures. Do not change reference truth or infer label correctness from tool success.','admitted':0}
(here/'visible-clarification-disposition.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps({k:v for k,v in out.items() if k not in ('riskCases','results')}))
