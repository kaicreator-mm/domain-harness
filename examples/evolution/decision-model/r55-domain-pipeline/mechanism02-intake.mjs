import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {digest,validateTask,bind} from '../r52-dm2-compact/compact.mjs';
import {indexQuestion} from '../r55-catalog/visible-span-index.mjs';
const [ar,br,scaleFile]=process.argv.slice(2),read=p=>JSON.parse(fs.readFileSync(p)),bytes=p=>fs.readFileSync(p),sha=b=>createHash('sha256').update(b).digest('hex'),cnt=(o,k,n=1)=>o[k]=(o[k]??0)+n;
function check(root,name){const m=read(path.join(root,name));const f=Array.isArray(m.files)?Object.fromEntries(m.files.map(x=>[x.fileName,x])):m.files;for(const [n,v] of Object.entries(f)){const b=bytes(path.join(root,n));assert.equal(b.length,v.bytes,n);assert.equal(sha(b),v.sha256,n)}return {manifest:m,sha:sha(bytes(path.join(root,name))),files:Object.keys(f).length}}
const a=check(ar,'manifest.json'),b=check(br,'root-manifest.json'),scale=read(scaleFile),extScale=read(path.join(br,'scale-test-receipt.json'));
const mechanisms=new Map(),groups=new Set(),ids=new Set(),questions=new Set(),novelty={},classification={},stage={},risks=[],riskCounts={},parents=new Map(),byDomain={},changedTyped={},proposalCounts={};
const risk=(id,kind,detail)=>{cnt(riskCounts,kind);risks.push({id,kind,detail})};
function differences(a,b,p=''){
 if(digest(a)===digest(b))return [];
 if(a&&b&&typeof a==='object'&&typeof b==='object'&&!Array.isArray(a)&&!Array.isArray(b)){return [...new Set([...Object.keys(a),...Object.keys(b)])].flatMap(k=>differences(a[k],b[k],p?p+'.'+k:k))}
 return [p];
}
for(const wave of ['wave-01','wave-02']){
 const r=path.join(ar,wave);check(r,'manifest.json');
 const v=read(path.join(r,'visible-inputs.json')),ann=read(path.join(r,'author-annotations.json')),ledger=read(path.join(r,'contrast-ledger.json')),mr=read(path.join(r,'mechanism-register.json')),coverage=read(path.join(r,'coverage-and-novelty.json'));
 for(const t of coverage.digestEquivalenceTestVectors??[])assert.equal(digest(t.input),t.sha256CompactMjs);
 const vm=new Map(),am=new Map(),seen=new Set();
 for(const m of mr.mechanisms){assert(!mechanisms.has(m.generatorMechanismId)&&m.formalSlot===null);mechanisms.set(m.generatorMechanismId,m);cnt(novelty,m.noveltyCategory);cnt(classification,m.classification);if(!parents.has(m.parentMechanismId))parents.set(m.parentMechanismId,[]);parents.get(m.parentMechanismId).push(m.generatorMechanismId)}
 for(const f of v.visibleExpressions){
  const id=f.visibleExpressionId;assert(!ids.has(id)&&f.formalSlot===null&&f.status==='CANDIDATE_NOT_SEALED');ids.add(id);vm.set(id,f);questions.add(f.task.question);cnt(stage,f.stage);cnt(byDomain,f.domain);
  assert.equal(f.taskDigest,digest(f.task));assert.equal(f.questionSHA256,sha(f.task.question));assert.deepEqual(f.spanIndex,indexQuestion(f.task.question));
  assert.equal(f.language,f.task.language);
  if(f.stage==='POST_OBSERVATION_BRANCH')risk(id,'POST_OBSERVATION_SCHEMA_ONLY_NO_ACTUAL_FACT',f.allowedObservedFacts);
  if(f.domain==='catalog')validateTask(f.task);
 }
 for(const x of ann.annotations){
  const f=vm.get(x.visibleExpressionId);assert(f&&!am.has(x.visibleExpressionId));am.set(x.visibleExpressionId,x);
  for(const k of ['taskDigest','questionSHA256','domain','causalGroupId','arm','language','stage','generatorMechanismId','parentMechanismId'])assert.equal(x[k],f[k]);
  const t=x.authorLabels;assert.equal(t.nativeResult,'NOT_EXECUTED_NO_FABRICATED_RECEIPT');assert(t.evidenceSpanIds.every(id=>f.spanIndex.spans.some(s=>s.id===id)));
  const p=t.proposal;cnt(proposalCounts,p?.action??'NULL');
  if(f.domain==='catalog'&&p){
   try{bind(f.task,p);if(p.action==='PROPOSE'&&((p.focus==='remaining'&&p.requestIds.length!==1)||(['increment','largerRemaining'].includes(p.focus)&&p.requestIds.length!==2)))risk(f.visibleExpressionId,'CATALOG_ARTIFACT_CARDINALITY',p);if(p.focus==='budgetBoundary'&&p.requestIds.length===2)risk(f.visibleExpressionId,'PAIR_BOUNDARY_PARTIAL_ARTIFACT',p)}catch(e){risk(f.visibleExpressionId,'CATALOG_BIND_FAILURE',String(e.message))}
  }
 }
 assert.equal(vm.size,am.size);
 for(const g of ledger.entries){
  assert(mechanisms.has(g.generatorMechanismId));
  if(!g.executableData){assert.equal(g.verdict,'CONTRACT_GAP');assert.equal(g.causalGroupId,null);continue}
  assert(!groups.has(g.causalGroupId));groups.add(g.causalGroupId);
  const fs=[...g.arm0FamilyIds,...g.arm1FamilyIds].map(id=>vm.get(id));assert.equal(fs.length,4);assert(fs.every(f=>f&&f.causalGroupId===g.causalGroupId&&f.generatorMechanismId===g.generatorMechanismId));assert.deepEqual(fs.map(f=>f.arm+':'+f.language).sort(),['arm_0:en','arm_0:zh','arm_1:en','arm_1:zh']);
  for(const f of fs){assert(!seen.has(f.visibleExpressionId));seen.add(f.visibleExpressionId)}
  const strip=f=>Object.fromEntries(Object.entries(f.task).filter(([k])=>!['question','language'].includes(k)));
  for(const arm of ['arm_0','arm_1']){const xs=fs.filter(f=>f.arm===arm);assert.deepEqual(strip(xs[0]),strip(xs[1]))}
  const diff=differences(strip(fs[0]),strip(fs[2]));cnt(changedTyped,diff.length?'CHANGED':'UNCHANGED');
  if(diff.some(k=>!g.changedTypedFields.some(p=>k===p||k.startsWith(p+'.')||p.startsWith(k+'.')))||g.changedTypedFields.some(p=>!diff.some(k=>k===p||k.startsWith(p+'.')||p.startsWith(k+'.'))))risk(g.causalGroupId,'TYPED_CHANGE_DECLARATION_MISMATCH',{actual:diff,declared:g.changedTypedFields});
  const p0=am.get(fs[0].visibleExpressionId).authorLabels.proposal,p1=am.get(fs[2].visibleExpressionId).authorLabels.proposal;
  if(digest(p0)===digest(p1))risk(g.causalGroupId,'SAME_PROPOSAL_NOT_PROVEN_RESIDUAL',g.classification);
 }
 assert.equal(seen.size,vm.size);
}
assert.equal(mechanisms.size,72);assert.equal(ids.size,264);assert.equal(groups.size,66);
assert.equal(scale.totalGroupsActual,1000);assert.equal(scale.totalVisibleExpressionsActual,4000);assert.equal(scale.visibleIdCollisionCount,0);assert.equal(scale.seedReproducibilitySha256,extScale.seedReproducibilitySha256);
assert.deepEqual(scale.perRecipeStats.map(r=>[r.recipeId,r.tierVisibleDigests]),extScale.perRecipeStats.map(r=>[r.recipeId,r.tierVisibleDigests]));
const result={schema:'dh-r55-mechanism-generator02-intake/v1',status:'SOURCE_BOUND_A_CANDIDATES_B_RUNTIME_REPLAY_PASS_NOT_QUALIFIED',a:{manifestSHA256:a.sha,files:a.files,mechanisms:72,designOnly:6,groups:66,expressions:264,uniqueQuestions:questions.size,novelty,classification,stage,byDomain,changedTyped,parentCount:parents.size,parents:Object.fromEntries(parents),proposalCounts,riskCounts,risks},b:{manifestSHA256:b.sha,files:b.files,sourceZipSHA256:b.manifest.files.find(f=>f.fileName==='generator-source.zip').sha256,nodeVersion:scale.nodeVersion,recipes:scale.recipesCount,groups:scale.totalGroupsActual,expressions:scale.totalVisibleExpressionsActual,holdExpressions:scale.totalHoldExpressions,uniqueQuestionsSumPerTier:scale.totalUniqueQuestions,duplicateQuestionClustersSumPerTier:scale.totalDuplicateQuestionClusters,repeatTypedRequestClustersSumPerTier:scale.totalRepeatedTypedRequestClusters,wallMs:scale.totalDurationMs,groupsPerSecond:scale.groupsPerSecond,seedSHA256:scale.seedReproducibilitySha256,allThirtyRecipeTierDigestsMatch:true},fitAuthorized:false,admitted:0,formalSlotsAdded:0,modelCalls:0,newNativeCalls:0,dev:'NOT_READ',heldout:'NOT_READ',limits:'A author novelty/classification not independent; no native outcomes, nonCatalog contract semantics not certified. Post-observation schema descriptions are not actual observations. B own tests/scale reproducibility are technical only; question uniqueness stats are per recipe/tier sums, not global uniqueness or independent data diversity.'};
console.log(JSON.stringify(result,null,2));
