"""Disposition of exact B003 clean-projection conflicts; no semantic seal."""
import pathlib,sys,collections
from gemini_intake import strict,sha,require,canonical
root,src=map(pathlib.Path,sys.argv[1:3])
read=lambda p:strict(p.read_bytes())
r=read(root/'intake-receipt.json');require(r['sourceBoundCases']==6000 and r['root']['sha256']==sha((root/'manifest.json').read_bytes()),'CLEAN_ROOT')
original=read(src/'manifest.json');require(sha((src/'manifest.json').read_bytes())=='74641d99323e0a6b8e53e5e5b715eb2e8e0da17762a2e465f20edc62e324c26c','ORIGINAL_ROOT')
results=[]
for d in r['domains']:
 dom=d['domain'];p=root/dom;o=src/dom
 m=read(p/'manifest.json');require(sha((p/'manifest.json').read_bytes())==d['manifest']['sha256'],'MANIFEST')
 raw=(p/'decision-supervision-clean.json').read_bytes();require(sha(raw)==m['files']['decision-supervision-clean.json']['sha256'],'LABEL_BYTES')
 om=read(o/'manifest.json');require(sha((o/'manifest.json').read_bytes())==original['domains'][dom]['manifestSha256'],'ORIGINAL_MANIFEST')
 for n in ['inputs.json','references.json','decision-supervision.json']:
  require(sha((o/n).read_bytes())==om['files'][n]['sha256'],'ORIGINAL_FILE')
 rows={x['id']:x for x in read(o/'inputs.json')};refs={x['id']:x for x in read(o/'references.json')};labels={x['id']:x for x in strict(raw)}
 require(len(rows)==len(refs)==len(labels)==500 and set(rows)==set(labels)==set(refs),'ID_BIND')
 reasons=collections.defaultdict(set);family=collections.defaultdict(list)
 for id,x in labels.items():
  row=rows[id];require(x['family']==row['family'] and row['split']=='train','FAMILY')
  family[x['family']].append(id)
  if x['reviewDisposition']=='HOLD_FOR_REVIEW':reasons[x['family']].add('AUTHOR_HOLD')
 for x in d['visibleSnippetRisks']:reasons[rows[x['id']]['family']].add('NONEXACT_VISIBLE_WITNESS')
 conflicts=[]
 for x in d['catalogProposalConflicts']:
  id=x['id'];row=rows[id];l=labels[id];ref=refs[id];prop={k:l[k] for k in ('action','focus','requestIds')}
  require(prop==x['proposed'] and ref['expectedProposal']==x['originalReference'],'PROPOSAL_BIND')
  require(row['stratum'] in ('conditionalReimbursement','priorClearance') and prop['focus']=='feasibility' and ref['expectedProposal']['focus']=='budgetBoundary' and {**prop,'focus':'budgetBoundary'}==ref['expectedProposal'],'UNEXPECTED_CONFLICT')
  reasons[row['family']].add('FOCUS_AND_CONTEXT_CONTRACT_CONFLICT')
  conflicts.append({'id':id,'family':row['family'],'language':row['language'],'stratum':row['stratum'],'question':row['task']['question'],'originalProposal':ref['expectedProposal'],'cleanProposal':prop,'cleanContext':l['contextObligation'],'cleanRoles':l['roleBindings'],'disposition':'HOLD_BOTH_VARIANTS_UNRESOLVED_SEMANTIC_CONTRACT','reason':'v2 supports reimbursement/current authorization handoff under budgetBoundary, not feasibility; changing focus may remove obligations. General prior clearance cannot be assigned to A/B without visible support. Do not silently rewrite either reference or clean label.'})
 require(len(family)==250 and all(len(v)==2 for v in family.values()),'PAIR')
 held=[{'family':k,'caseIds':sorted(family[k]),'reasons':sorted(v)} for k,v in sorted(reasons.items())]
 result={'domain':dom,'cases':500,'families':250,'heldFamilies':len(held),'heldCases':sum(len(x['caseIds']) for x in held),'eligibleForFurtherSemanticReviewCases':500-sum(len(x['caseIds']) for x in held),'holds':held,'proposalConflicts':conflicts}
 results.append(result)
 print(dom,result['heldFamilies'],result['heldCases'],len(conflicts),flush=True)
out={'schema':'dh-r55-b003-clean-family-disposition/v1','status':'FAMILY_LEVEL_HOLD_CANDIDATE_ONLY','sourceRootSHA256':r['root']['sha256'],'sourceIntakeSHA256':sha((root/'intake-receipt.json').read_bytes()),'cases':6000,'heldFamilies':sum(x['heldFamilies'] for x in results),'heldCases':sum(x['heldCases'] for x in results),'eligibleForFurtherSemanticReviewCases':sum(x['eligibleForFurtherSemanticReviewCases'] for x in results),'proposalConflictCases':sum(len(x['proposalConflicts']) for x in results),'results':results,'limitations':'Family-level union of author holds and verified exact structural conflicts only; remaining candidates not independently semantically certified. Neither source nor clean reference changed. No fit, score or dispatch.','admitted':0}
(root/'family-disposition.json').write_text(__import__('json').dumps(out,ensure_ascii=False,indent=2)+'\n');print(__import__('json').dumps({k:v for k,v in out.items() if k!='results'}))
