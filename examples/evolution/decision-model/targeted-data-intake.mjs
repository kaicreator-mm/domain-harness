import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {sha} from './prepare-prediction.mjs';
// Error pattern summaries guide new scenario authoring; no predicted or gold
// label, failed row text, or evaluation instance is returned as training data.
export function improvementPriorities(evidence){
 assert.equal(evidence.schema,'dh-product-development-run-evidence/v1');
 const result={};
 for(const [split,contracts] of Object.entries(evidence.r2FailureAnalysis)){
  assert.ok(['calibration','validation'].includes(split),'DEVELOPMENT_ONLY');
  result[split]={};
  for(const [contract,g] of Object.entries(contracts)){
   assert.equal(g.errors.length,g.wrong,'ERROR_COUNT');
   const count=key=>Object.fromEntries([...new Set(g.errors.map(e=>e[key]))].sort().map(k=>[k,g.errors.filter(e=>e[key]===k).length]));
   result[split][contract]={wrong:g.wrong,requests:g.orders,distinctErrorFamilies:new Set(g.errors.map(e=>e.family)).size,highConfidence:g.errors.filter(e=>e.confidence>=.9).length,byType:count('kind'),byCategory:count('category'),byLanguage:count('language')};
  }
 }
 return {schema:'dh-domain-data-improvement-priorities/v1',status:'AUTHORING_GUIDANCE_ONLY',scope:'Development error pattern summaries, not supervised labels or proof of a unique root cause',results:result};
}
const canon=x=>Array.isArray(x)?x.map(canon):x&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canon(x[k])])):x;
const semantic=x=>JSON.stringify(canon({...x,candidates:[...x.candidates].sort((a,b)=>a.id.localeCompare(b.id,'en'))}));
const norm=x=>x.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'');
const dialogueKey=p=>JSON.stringify([p.decisionId,norm(p.context.utterance),p.context.visiblePriorTurn?.role??'',norm(p.context.visiblePriorTurn?.text??'')]);
const blocked=new Set(['expected','target','label','outcome','terminal','feedback','originalChoice','domainValidation','evidenceDigest','correct','modelOutput']);
const checkNoLabel=x=>{if(x&&typeof x==='object')for(const [k,v] of Object.entries(x)){assert.ok(!blocked.has(k),'LABEL_OR_POST_OUTCOME');checkNoLabel(v)}};
export function validateProposals(profileBytes,manifestBytes,priorInputs,proposalBytes){
 const profile=JSON.parse(profileBytes),manifest=JSON.parse(manifestBytes),proposals=JSON.parse(proposalBytes);
 assert.equal(sha(manifestBytes),profile.referenceSeal.manifestSha256,'MANIFEST_PIN');
 assert.equal(proposals.schema,'dh-targeted-domain-data-proposals/v1');assert.equal(proposals.status,'UNLABELED_REVIEW_REQUIRED');assert.ok(proposals.rows.length>0);
 assert.deepEqual(Object.keys(priorInputs).sort(),['calibration','train','validation'],'DEVELOPMENT_SPLITS_ONLY');
 const existing={ids:new Set(),families:new Set(),groups:new Set(),semantic:new Set(),dialogues:new Set()};
 for(const [split,bytes] of Object.entries(priorInputs)){
  assert.equal(sha(bytes),manifest.files[split+'/inputs.json'].sha256,'INPUT_PIN');
  for(const r of JSON.parse(bytes)){existing.ids.add(r.id);existing.families.add(r.family);existing.groups.add(r.sourceGroup);existing.semantic.add(semantic(r.input));existing.dialogues.add(dialogueKey(r.input))}
 }
 const byContract=new Map(profile.contracts.map(c=>[c.id,c])),ids=new Set(),semantics=new Set(),dialogues=new Set(),families=new Map(),groups=new Map(),counts={};
 for(const r of proposals.rows){
  checkNoLabel(r);
  assert.ok(r.split==='unassigned'&&r.proposedSplit==='train'&&r.sourceKind==='AUTHOR_SYNTHETIC_NOT_EXECUTED'&&profile.languages.includes(r.language),'PROPOSAL_SCOPE');
  for(const key of ['id','family','sourceGroup','focus'])assert.ok(typeof r[key]==='string'&&r[key],'PROPOSAL_IDENTITY');
  assert.ok(!ids.has(r.id)&&!existing.ids.has(r.id)&&!existing.families.has(r.family)&&!existing.groups.has(r.sourceGroup),'PRIOR_IDENTITY_OVERLAP');ids.add(r.id);
  const p=r.input,c=byContract.get(p?.decisionId);
  assert.ok(c&&Object.keys(p).sort().join(',')==='candidates,context,decisionId,goal'&&typeof p.goal==='string'&&p.goal&&p.context&&typeof p.context==='object'&&!Array.isArray(p.context),'INPUT_CONTRACT');
  assert.ok(Object.keys(p.context).every(k=>c.contextKeys.includes(k))&&c.requiredContextKeys.every(k=>Object.hasOwn(p.context,k)),'CONTEXT_CONTRACT');
  assert.ok(Array.isArray(p.candidates)&&p.candidates.length>=2&&p.candidates.every(x=>Object.keys(x).sort().join(',')==='definition,id'&&c.candidateIds.includes(x.id)&&typeof x.definition==='string'&&x.definition)&&new Set(p.candidates.map(x=>x.id)).size===p.candidates.length&&(c.candidateMode==='eligible-subset'||p.candidates.length===c.candidateIds.length),'CANDIDATES');
  const key=semantic(p);assert.ok(!existing.semantic.has(key)&&!semantics.has(key),'EXACT_SEMANTIC_OVERLAP');semantics.add(key);
  assert.ok(typeof p.context.utterance==='string'&&p.context.utterance.trim(),'UTTERANCE');
  const dialog=dialogueKey(p);assert.ok(!existing.dialogues.has(dialog)&&!dialogues.has(dialog),'NORMALIZED_DIALOGUE_OVERLAP');dialogues.add(dialog);
  const familyKey=JSON.stringify([p.decisionId,r.sourceGroup,r.focus]),groupKey=JSON.stringify([p.decisionId,r.family]);
  if(families.has(r.family))assert.equal(families.get(r.family),familyKey,'FAMILY_BOUNDARY');else families.set(r.family,familyKey);
  if(groups.has(r.sourceGroup))assert.equal(groups.get(r.sourceGroup),groupKey,'SOURCE_GROUP_BOUNDARY');else groups.set(r.sourceGroup,groupKey);
  const n=counts[c.id]??={rows:0,byLanguage:{},byFocus:{}};n.rows++;n.byLanguage[r.language]=(n.byLanguage[r.language]??0)+1;n.byFocus[r.focus]=(n.byFocus[r.focus]??0)+1;
 }
 return {schema:'dh-targeted-proposal-intake/v1',status:'AUTHOR_INPUTS_VALIDATED_UNLABELED',proposalSha256:sha(proposalBytes),rows:ids.size,families:families.size,sourceGroups:groups.size,supervisedLabels:0,counts,checkedPriorPartitions:['train','calibration','validation'],independentTestOverlap:'PENDING_INDEPENDENT_REVIEW',semanticNearDuplicateReview:'PENDING_INDEPENDENT_REVIEW',adjudication:'PENDING_INDEPENDENT_REVIEW'};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [e,p,m,t,c,v,q,out]=process.argv.slice(2);assert.ok(out);
 const evidence=readFileSync(e),proposals=readFileSync(q);
 assert.equal(sha(evidence),JSON.parse(proposals).sourceEvidenceSha256,'SOURCE_EVIDENCE_PIN');
 const result={priorities:improvementPriorities(JSON.parse(evidence)),intake:validateProposals(readFileSync(p),readFileSync(m),{train:readFileSync(t),calibration:readFileSync(c),validation:readFileSync(v)},proposals)};
 writeFileSync(out,JSON.stringify(result,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify(result.intake));
}
