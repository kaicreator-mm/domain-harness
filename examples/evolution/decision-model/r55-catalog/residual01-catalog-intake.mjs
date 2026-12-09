import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {digest,validateTask,project,bind} from '../r52-dm2-compact/compact.mjs';
import {indexQuestion} from './visible-span-index.mjs';
import {aggregate} from './evidence-polarity.mjs';
import {contextMenu} from './orthogonal-context-menu.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex'),read=p=>JSON.parse(fs.readFileSync(p)),bytes=p=>fs.readFileSync(p);
const root=process.argv[2],m=read(path.join(root,'manifest.json'));
const src='d0689ef43908db7d58f5dbfc242933d85ebe0073';
const local=n=>new URL(n,import.meta.url);
const baselineBytes=bytes(local('polarity-template-baseline-result.json'));
const baselineSourceSHA256=sha(bytes(local('polarity-template-baseline.mjs')));
const {predict}=await import('./polarity-template-baseline.mjs');
assert.equal(sha(bytes(local('polarity-template-baseline-result.json'))),sha(baselineBytes),'FROZEN_BASELINE_RESULT_DRIFT');
const check=(p,meta)=>{const b=bytes(p);assert.equal(b.length,meta.bytes);assert.equal(sha(b),meta.sha256)};
const status=x=>assert(x.sourceHead===src&&x.status==='CANDIDATE_NOT_SEALED');
status(m);assert.equal(m.formalTrainSlotsAdded,0);
for(const [n,v] of Object.entries(m.files))check(path.join(root,n),v);
const families=new Map(),groups=new Map(),bindings=new Set(),questions=new Set(),mechanisms=new Map(),annMap=new Map(),risks=[],waveResults=[],vectors=new Map();
const cnt=(o,k,n=1)=>o[k]=(o[k]??0)+n;
const counts={},labelCounts={},aggregateCounts={},baseline={},riskCounts={},baselineClaims=new Set(['NONE','MANDATORY','CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED']);
const risk=(id,kind,detail)=>{cnt(riskCounts,kind);risks.push({id,kind,detail})};
const allowedKeys=new Set(['NONE','MANDATORY:A','MANDATORY:B','REIMBURSEMENT:A','REIMBURSEMENT:B','CURRENT_AUTHORIZATION:A','CURRENT_AUTHORIZATION:B','CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED','NO_TRANSFER_BETWEEN_PREVIEWS','COMPARE_SEPARATE_ALLOWANCES']);
const same=(a,b)=>digest(a)===digest(b);
for(const wave of ['wave-01','wave-02']){
 const w=path.join(root,wave),wm=read(path.join(w,'manifest.json'));status(wm);
 for(const [n,v] of Object.entries(wm.files))check(path.join(w,n),v);
 const vi=read(path.join(w,'visible-inputs.json')),aa=read(path.join(w,'author-annotations.json')),cl=read(path.join(w,'contrast-ledger.json'));[vi,aa,cl].forEach(status);
 const fm=new Map(),am=new Map(),bm=new Map();
 for(const f of vi.visibleFamilies){
  assert(f.formalSlot===null&&f.status==='CANDIDATE_NOT_SEALED'&&f.visibleFamilyId.startsWith('r55-residual01-cat-'));
  assert(!families.has(f.visibleFamilyId)&&!questions.has(f.task.question));questions.add(f.task.question);families.set(f.visibleFamilyId,f);fm.set(f.visibleFamilyId,f);
  validateTask(f.task);assert.equal(f.task.language,f.language);
  assert(f.task.requests.every(q=>['9780306406157','9780131103627'].includes(q.request.isbn)&&q.request.revision==='isbn13-2026-11-24'));
  assert.equal(f.taskDigest,digest(f.task));assert.equal(f.questionSHA256,sha(f.task.question));assert.deepEqual(f.spanIndex,indexQuestion(f.task.question));
  if(!mechanisms.has(f.generatorMechanismId))mechanisms.set(f.generatorMechanismId,new Set());
  mechanisms.get(f.generatorMechanismId).add(f.causalGroupId);
 }
 for(const b of vi.caseBindings){
  assert(!bindings.has(b.caseBindingId));bindings.add(b.caseBindingId);const f=fm.get(b.visibleFamilyId);assert(f);
  assert.equal(b.formalSlot,null);assert.deepEqual(b.task,f.task);assert.equal(b.taskDigest,f.taskDigest);
  for(const k of ['causalGroupId','paraphraseGroupId','generatorMechanismId','category','arm','language','questionSHA256','scopeId'])assert.equal(b[k],f[k]);
  if(!bm.has(b.visibleFamilyId))bm.set(b.visibleFamilyId,[]);bm.get(b.visibleFamilyId).push(b.hostWorld);
 }
 for(const [id,f] of fm)assert.deepEqual(bm.get(id).sort(),['high','low']);
 for(const a of aa.annotations){
  const id=a.visibleFamilyId,f=fm.get(id);assert(f&&!annMap.has(id));am.set(id,a);annMap.set(id,a);
  for(const k of ['causalGroupId','paraphraseGroupId','generatorMechanismId','category','arm','language','taskDigest','questionSHA256'])assert.equal(a[k],f[k]);
  const keyset=new Set(),cv=new Map(),s=a.candidateSemanticAnnotation;
  for(const c of a.atomicClaimPolarities){
   assert.equal(c.claimKey,c.claim.kind+(c.claim.id?':'+c.claim.id:''));assert(allowedKeys.has(c.claimKey)&&!keyset.has(c.claimKey));keyset.add(c.claimKey);
   assert.equal(c.claimDigest,digest(c.claim));assert.equal(c.spanVector.length,f.spanIndex.spans.length);assert.equal(c.aggregatedAssessment,aggregate(c.spanVector));
   assert.equal(c.spanRationales.length,c.spanVector.length);
   c.spanRationales.forEach((r,i)=>{assert.equal(r.spanId,f.spanIndex.spans[i].id);assert.equal(r.polarity,c.spanVector[i]);assert(typeof r.rationale==='string'&&r.rationale.length>0)});
   cv.set(c.claimKey,c);cnt(aggregateCounts,c.aggregatedAssessment);c.spanVector.forEach(l=>cnt(labelCounts,l));
   if(baselineClaims.has(c.claim.kind)){
    const b=baseline[f.category]??={claims:0,spans:0,exactSpans:0,exactVectors:0,exactAggregates:0,expectedConflict:0,retainedConflict:0,expectedNonIrrelevant:0,matchedNonIrrelevant:0,confusion:{}};
    const got=predict(f.task.question,f.spanIndex.spans,c.claim);
    b.claims++;b.spans+=got.length;b.exactVectors+=Number(same(got,c.spanVector));b.exactAggregates+=Number(aggregate(got)===c.aggregatedAssessment);
    if(c.aggregatedAssessment==='CONFLICT'){b.expectedConflict++;b.retainedConflict+=Number(aggregate(got)==='CONFLICT')}
    got.forEach((v,i)=>{const e=c.spanVector[i];b.exactSpans+=Number(v===e);cnt(b.confusion,e+'->'+v);if(e!=='IRRELEVANT'){b.expectedNonIrrelevant++;b.matchedNonIrrelevant+=Number(v===e)}});
   }
  }
  assert.deepEqual([...keyset].sort(),[...allowedKeys].sort());vectors.set(id,cv);
  cnt(counts,s.holdStatus);
  assert.equal(s.evidence.questionSHA256,f.questionSHA256);
  for(const [key,e] of Object.entries(s.evidence.supportingSpansByClaim)){
   const c=cv.get(key);assert(c);assert.equal(e.assessment,c.aggregatedAssessment);
   for(const [k,l] of [['supportingIds','SUPPORT'],['opposingIds','OPPOSE'],['uncertainIds','UNCERTAIN']])assert.deepEqual(e[k],f.spanIndex.spans.filter((_,i)=>c.spanVector[i]===l).map(x=>x.id));
  }
  if(s.compatibleProposal){
   try{const p=s.compatibleProposal,v=project(f.task);bind(f.task,p);
    if(p.action==='PROPOSE'){
     if(!same([...p.requestIds].sort(),[...s.requestedItems].sort()))risk(id,'REQUEST_SCOPE_DISAGREEMENT',{proposal:p,requestedItems:s.requestedItems});
     if(['increment','largerRemaining'].includes(p.focus)&&p.requestIds.length!==2)risk(id,'ARTIFACT_CARDINALITY',p);
     if(p.focus==='remaining'&&p.requestIds.length!==1)risk(id,'ARTIFACT_CARDINALITY',p);
    }
   }catch(e){risk(id,'NATIVE_BIND_FAILURE',String(e.message))}
  }else if(s.holdStatus==='NONE')risk(id,'MISSING_PROPOSAL',null);
 }
 assert.equal(am.size,fm.size);
 for(const g of cl.groups){
  assert(!groups.has(g.causalGroupId));groups.set(g.causalGroupId,g);
  const ids=[...g.arm0FamilyIds,...g.arm1FamilyIds];assert.equal(ids.length,4);
  const fs=ids.map(id=>fm.get(id));assert(fs.every(f=>f&&f.causalGroupId===g.causalGroupId&&f.category===g.category&&f.generatorMechanismId===g.generatorMechanismId));
  assert.deepEqual(fs.map(f=>f.arm+':'+f.language).sort(),['arm_0:en','arm_0:zh','arm_1:en','arm_1:zh']);
  for(const f of fs){assert.deepEqual(f.task.requests,g.invariantFields.requests);for(const k of ['confirmed','current','readOnly','limits'])assert.deepEqual(f.task[k],g.invariantFields[k])}
  for(const lang of ['en','zh']){
   const a=fs.find(f=>f.arm==='arm_0'&&f.language===lang),b=fs.find(f=>f.arm==='arm_1'&&f.language===lang);
   assert.notEqual(a.task.question,b.task.question);
   const va=vectors.get(a.visibleFamilyId),vb=vectors.get(b.visibleFamilyId);
   const changed=[...allowedKeys].filter(k=>va.get(k).aggregatedAssessment!==vb.get(k).aggregatedAssessment);
   const sa=am.get(a.visibleFamilyId).candidateSemanticAnnotation,sb=am.get(b.visibleFamilyId).candidateSemanticAnnotation;
   if(!changed.length&&same(sa.compatibleProposal,sb.compatibleProposal)&&same(sa.atomicObligations,sb.atomicObligations))risk(g.causalGroupId,'NO_ATOMIC_OR_PROPOSAL_CONTRAST',lang);
  }
 }
 assert.equal(fm.size,cl.groups.length*4);assert.equal(vi.caseBindings.length,fm.size*2);
 waveResults.push({wave,groups:cl.groups.length,families:fm.size,bindings:vi.caseBindings.length,manifestSHA256:sha(bytes(path.join(w,'manifest.json')))});
}
assert.equal(groups.size,120);assert.equal(families.size,480);assert.equal(bindings.size,960);assert.equal(mechanisms.size,30);
const out={schema:'dh-r55-residual01-catalog-intake/v1',status:'STRUCTURAL_INTAKE_AND_FROZEN_BASELINE_AUTHOR_CANDIDATE_DIAGNOSTIC',rootManifestSHA256:sha(bytes(path.join(root,'manifest.json'))),waveResults,groups:groups.size,families:families.size,bindings:bindings.size,claimedMechanisms:mechanisms.size,mechanismGroupCounts:Object.fromEntries([...mechanisms].map(([k,v])=>[k,v.size])),counts,labelCounts,aggregateCounts,baselineSourceSHA256,baselineReference:'AUTHOR_CANDIDATE_ONLY_NOT_INDEPENDENT',baseline,riskCounts,risks,admitted:0,fitAuthorized:false,modelCalls:0,newNativeCalls:0,dev:'NOT_READ',heldout:'NOT_READ',limits:'Structural source parity, group invariance and frozen retrospective baseline against external author labels only. No semantic seal, no cross-split isolation, no model comparison or fit. Baseline only covers its four claim kinds/IDs; other claims excluded. Mechanism IDs are author claims, not proven independent mechanisms.'};
console.log('RESIDUAL_RESULT='+JSON.stringify(out));
