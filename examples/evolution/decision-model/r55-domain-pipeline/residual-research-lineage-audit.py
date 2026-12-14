"""Conservative cross-source linkage of three auxiliary research pools, not a formal split seal."""
import json,pathlib,hashlib,unicodedata,re,collections,sys
cat,multi,a,b,register=map(pathlib.Path,sys.argv[1:]);here=pathlib.Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def manifest(root,name,expected):
 assert sha(root/name)==expected
 m=read(root/name);fs=m['files'];fs={x['fileName']:x for x in fs} if isinstance(fs,list) else fs
 for n,v in fs.items():assert (root/n).stat().st_size==v['bytes'] and sha(root/n)==v['sha256'],n
manifest(cat,'manifest.json','3fd938c348f240d10d6be8a14c004dfe619fe06b5c9cfbd72b34f2323211ddc6')
manifest(multi,'manifest.json','dcd7adeb71129463ad0d32ceeaf812710c99fc4be42fc9729ab7759f34eb8908')
manifest(a,'manifest.json','d434a61d2ace0f1c988f18876d22baa9e3857c69347ae4b1ce2c7947a7f9da8e')
assert sha(b/'receipt.json')=='99752b10bf729a51e5cee08dbf33addc51a27d721b947efd96d74ada5dd7c72f'
for n,v in read(b/'receipt.json')['files'].items():assert (b/n).stat().st_size==v['bytes'] and sha(b/n)==v['sha256']
lineage=read(register);old={g['id']:g for g in lineage['groups']};assert len(old)==192
rows=[];groupmeta={}
def add(source,g,domain,parent,task,id,branch=None):
 key=source+':'+g
 m={'source':source,'domain':domain,'parent':parent,'branch':branch}
 if key in groupmeta:assert groupmeta[key]==m
 groupmeta[key]=m
 q=unicodedata.normalize('NFKC',task['question']).strip().casefold()
 # Numeric masking is a deliberately conservative linkage heuristic, not semantic equivalence.
 template=re.sub(r'\d+(?:\.\d+)?','<n>',re.sub(r'\s+',' ',q))
 t=digest([domain,task.get('request',task.get('requests',task))])
 rows.append({'group':key,'id':id,'source':source,'q':q,'template':template,'typed':t})
for w in sorted(cat.glob('wave-*')):
 for x in read(w/'visible-inputs.json')['visibleFamilies']:
  g=old[x['causalGroupId']];add('residual01',g['id'],g['domain'],g['parent'],x['task'],x['visibleFamilyId'],g['mechanism'])
for d in ['repair-quote','air-quality','education-learning']:
 for w in sorted((multi/d).glob('wave-*')):
  for x in read(w/'visible-inputs.json')['items']:
   g=old[x['causalGroupId']];add('residual01',g['id'],g['domain'],g['parent'],x['task'],x['id'],g['mechanism'])
for w in sorted(a.glob('wave-*')):
 for x in read(w/'visible-inputs.json')['visibleExpressions']:add('mechanism02',x['causalGroupId'],x['domain'],x['parentMechanismId'],x['task'],x['visibleExpressionId'],x['generatorMechanismId'])
anns={x['visibleId']:x for x in read(b/'author-annotations.json')}
for x in read(b/'visible-inputs.json'):
 y=anns[x['visibleId']];add('targeted03',y['causalGroupId'],y['domain'],y['parentMechanism'],x['task'],x['visibleId'],y['mechanismBranchId'])
assert len(rows)==1256 and len(groupmeta)==314
assert all(n==4 for n in collections.Counter(r['group'] for r in rows).values())
uf={g:g for g in groupmeta}
def root(g):
 while uf[g]!=g:
  uf[g]=uf[uf[g]];g=uf[g]
 return g
def union(a,b):uf[root(b)]=root(a)
def link(groups):
 gs=sorted(set(groups))
 for g in gs[1:]:union(gs[0],g)
stats={}
for k in ['q','template','typed']:
 idx=collections.defaultdict(list)
 for r in rows:idx[r[k]].append(r)
 cross=[v for v in idx.values() if len({r['source'] for r in v})>1]
 stats[k]={'distinct':len(idx),'crossSourceClusters':len(cross),'affectedGroups':len({r['group'] for v in cross for r in v}),'crossSourceExamples':[{'groups':sorted({r['group'] for r in v}),'sources':sorted({r['source'] for r in v})} for v in cross[:12]]}
 for v in idx.values():link(r['group'] for r in v)
parents=collections.defaultdict(list)
for g,v in groupmeta.items():parents[(v['source'],v['parent'])].append(g)
for gs in parents.values():link(gs)
# Preserve known local conservative components from previous receipt.
for c in lineage['components']:link('residual01:'+g for g in c['groups'])
# Explicit cross-source reuse links and conservative parent alias hypotheses.
aliases=[
 ('targeted03','role_reversal_mandatory_vs_optional','catalog:cat1_mandatory_role'),
 ('targeted03','explicit_none_with_generic_caution_vs_real_obligation','catalog:cat2_none_vs_obligation'),
 ('targeted03','same_span_mixed_polarity_vs_cross_span_contradiction','catalog:cat3_same_span_mixed_vs_clear'),
 *[('targeted03','general_vs_specific_auth_and_single_vs_pair_increment_scope',x) for x in ['catalog:cat4_prior_auth_vs_current_specific','catalog:cat5_single_cap_vs_pair_rule','catalog:cat6_context_object_vs_joint_request']],
 ('targeted03','text_vs_typed_request_conflict_vs_aligned','multi:M4_explicit_intent_param_conflict_vs_aligned'),
 ('mechanism02','cat1-mech5-b-only-unmarked-a','catalog:cat1_mandatory_role'),
 ('mechanism02','r55-residual01-repair-quote-caution','multi:M3_generic_caution_vs_explicit_clarification_condition'),
 ('mechanism02','r55-residual01-air-quality-conflict','multi:M4_explicit_intent_param_conflict_vs_aligned'),
 ('mechanism02','r55-residual01-education-learning-conflict','multi:M4_explicit_intent_param_conflict_vs_aligned')]
for src,p,oldp in aliases:
 assert parents[(src,p)] and parents[('residual01',oldp)]
 link(parents[(src,p)]+parents[('residual01',oldp)])
components=collections.defaultdict(list)
for g in groupmeta:components[root(g)].append(g)
cs=[]
for gs in sorted(components.values(),key=lambda x:(-len(x),sorted(x)[0])):
 cs.append({'groups':len(gs),'sources':dict(collections.Counter(groupmeta[g]['source'] for g in gs)),'domains':sorted({groupmeta[g]['domain'] for g in gs}),'groupIds':sorted(gs)})
assert sum(x['groups'] for x in cs)==314
out={'schema':'dh-r55-three-research-pool-lineage/v1','status':'CONSERVATIVE_LOCAL_CROSS_SOURCE_LINKS_NOT_FORMAL_SPLIT','groups':314,'expressions':1256,'sources':dict(collections.Counter(r['source'] for r in rows)),'linkage':stats,'aliases':aliases,'components':cs,'targetedGroupsLinkedToResidual01':sum(c['sources'].get('targeted03',0) for c in cs if 'residual01' in c['sources']),'fitAuthorized':False,'admitted':0,'limits':'Only three auxiliary research pools; typed payload signature deliberately ignores host metadata, numeric mask heuristic and aliases are conservative grouping evidence, not proof of equivalent semantics. No formal corpus or Dev/heldout inspection, no split allocation, no independent semantic qualification.'}
print(json.dumps(out,ensure_ascii=False,indent=2))
