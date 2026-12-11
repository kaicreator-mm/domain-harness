import pathlib,json,hashlib,collections,subprocess
p=pathlib.Path(__file__).resolve().parent
out=p/'d0-semantic-pilot'
sha=lambda b:hashlib.sha256(b).hexdigest()
read=lambda f:json.loads(f.read_bytes())
selection={
 'repair':('ceiling','ambiguous-rule'),'air':('category-boundary','unverified-source'),
 'water':('similarity-vs-flow','directed-reachability'),'workshop':('downtime','budget'),
 'inventory':('zero-stock','permission-boundary'),'order':('policy-contrast','missing-policy'),
 'transport':('segment-window','priority'),'education':('transitive','item-scope'),
 'support':('sla-boundary','waiting'),'energy':('threshold','missing-slot'),
 'compliance':('attachment','pending')}
o=read(p/'portfolio-pair-disposition.json');assert o['dispatch'] is False
holds={x['domain']:set(x['heldCases']) for x in o['domains']}
rows=[];pairs=[];pins={}
def pin(f):
 pins[str(f.relative_to(p.parent))]=sha(f.read_bytes())
for domain,(en,zh) in selection.items():
 q=p.parent/('r55-'+domain);inp=q/'pilot-03-inputs.json';pin(inp)
 worldfile=q/'pilot-03-host-worlds.json';worlds=read(worldfile) if worldfile.exists() else {}
 if worldfile.exists():pin(worldfile)
 groups=collections.defaultdict(list)
 for x in read(inp):
  if x['split']=='train' and x['id'] not in holds[domain]:groups[x['family']].append(x)
 for lang,stratum in [('en',en),('zh',zh)]:
  family,rr=next((k,v) for k,v in sorted(groups.items()) if len(v)==2 and v[0]['language']==lang and v[0]['stratum']==stratum)
  pairId='pair-'+sha(('r55-d0-pilot:'+family).encode())[:16];ids=[]
  for r in sorted(rr,key=lambda x:x['id']):
   sourceId='src-'+sha(('r55-d0-pilot:'+r['id']).encode())[:20]
   item={'sourceId':sourceId,'pairId':pairId,'domain':domain,'language':lang,'question':r['task']['question'],'request':r['task']['request'],'hostScope':r['hostScope'],'world':worlds.get(r['id'],{})}
   item['sourceSHA256']=sha(json.dumps(item,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())
   rows.append(item);ids.append(sourceId)
  pairs.append({'pairId':pairId,'domain':domain,'language':lang,'sourceIds':ids})
assert len(rows)==44 and len(pairs)==22 and len({r['sourceId'] for r in rows})==44
s={'scope':'EXISTING_TRAIN_CANDIDATE_SOURCE_ONLY_SEMANTIC_PILOT','rows':rows,'pairs':pairs}
(out/'source.json').write_text(json.dumps(s,ensure_ascii=False,indent=2)+'\n')
pin(p/'portfolio-pair-disposition.json')
m={'schema':'dh-r55-d0-semantic-pilot-source/v1','sourceSHA256':sha((out/'source.json').read_bytes()),'rulesSHA256':sha((out/'rules.md').read_bytes()),'taskSHA256':sha((out/'task.md').read_bytes()),'rows':44,'pairs':22,'domains':11,'languages':{'en':22,'zh':22},'qualification':'NOT_QUALIFIED','sourceSplit':'train-candidate','dispatch':False}
(out/'manifest.json').write_text(json.dumps(m,indent=2)+'\n')
# Internal source provenance; intentionally not in reviewer ZIP.
(p/'d0-semantic-pilot-provenance.json').write_text(json.dumps({'sourceHead':subprocess.check_output(['git','rev-parse','HEAD']).decode().strip(),'sourcePins':pins,'selection':selection,'manifest':m,'scope':'NO_HOLDOUT_NO_MODEL_EVALUATION'},indent=2)+'\n')
print(json.dumps(m))
