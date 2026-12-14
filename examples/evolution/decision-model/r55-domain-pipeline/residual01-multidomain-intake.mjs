import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {digest} from './pipeline.mjs';
import {indexQuestion} from '../r55-catalog/visible-span-index.mjs';
import {aggregate} from '../r55-catalog/evidence-polarity.mjs';
const root=process.argv[2],read=p=>JSON.parse(fs.readFileSync(p)),bytes=p=>fs.readFileSync(p),sha=b=>createHash('sha256').update(b).digest('hex');
const m=read(path.join(root,'manifest.json')),src='d0689ef43908db7d58f5dbfc242933d85ebe0073';
const check=(p,h,n)=>{const b=bytes(p);assert.equal(sha(b),h);assert.equal(b.length,n)};
const status=x=>assert(x.sourceHead===src&&x.candidateStatus==='CANDIDATE_NOT_SEALED'&&x.qualificationStatus==='NOT_QUALIFIED'&&x.formalTrainSlotsAdded===0);
status(m);
for(const [n,v] of Object.entries(m.files))check(path.join(root,n),v.sha256,v.bytes);
check(path.join(root,m.summaryFile.path),m.summaryFile.sha256,m.summaryFile.bytes);
const defs={
 'repair-quote':{source:'examples/native-domain-app/intent/repair-quote.ts',element:'RepairQuoteElement',required:['tenant','intents','service','source','policyRevision','asOf','quote','inspection'],optional:[]},
 'air-quality':{source:'examples/native-domain-app/intent/air-quality.ts',element:'AirQualityElement',required:['station','scheme','requestedDay'],optional:['observation','pending']},
 'education-learning':{source:'examples/evolution/decision-model/r55-wave3/wave3-native.mjs',element:'EducationPlanningElement',required:['tenant','revision','topic','completed','questionId'],optional:['answer']}
};
const keys=(o,required,optional=[])=>{assert(o&&typeof o==='object'&&!Array.isArray(o));assert(required.every(k=>Object.hasOwn(o,k)));assert(Object.keys(o).every(k=>required.includes(k)||optional.includes(k)))};
const str=x=>typeof x==='string'&&x.length>0,int=x=>Number.isSafeInteger(x);
function typed(d,x,host){
 const q=x.task.request;keys(x.task,['language','question','request']);keys(q,defs[d].required,defs[d].optional);
 if(d==='repair-quote'){
  assert.equal(q.tenant,host);assert.deepEqual(q.intents,['quote']);assert([q.service,q.source,q.policyRevision].every(str));assert(int(q.asOf)&&q.asOf>=1&&int(q.quote)&&q.quote>=0&&['ready','pending'].includes(q.inspection));
 }else if(d==='air-quality'){
  assert.equal(q.station,host);assert(str(q.scheme)&&int(q.requestedDay)&&q.requestedDay>=1);
  if(Object.hasOwn(q,'observation')){keys(q.observation,['index','day','source']);assert(int(q.observation.index)&&q.observation.index>=0&&int(q.observation.day)&&q.observation.day>=1&&str(q.observation.source))}
  if(Object.hasOwn(q,'pending'))assert(typeof q.pending==='boolean');
 }else{
  assert.equal(q.tenant,host);assert([q.revision,q.topic,q.questionId].every(str));assert(Array.isArray(q.completed)&&q.completed.length<=16&&q.completed.every(str)&&new Set(q.completed).size===q.completed.length);
  if(Object.hasOwn(q,'answer'))assert(int(q.answer));
 }
}
const cnt=(o,k,n=1)=>o[k]=(o[k]??0)+n;
const all=new Set(),questions=new Set(),gs=new Set(),domains={},crossMechanism={},groups=[],riskCounts={},risks=[];
const risk=(id,kind)=>{cnt(riskCounts,kind);risks.push({id,kind})};
const decisions=['PRE_CALL_ASK','SUBMIT_READ_ONLY_NATIVE','HOLD'];
for(const [d,def] of Object.entries(defs)){
 const x={groups:0,expressions:0,claims:0,spans:0,decisions:{},labels:{},typedBuckets:0,typedOnlyMaxCorrect:0,typedOnlyAlwaysSubmitCorrect:0,contrastGroups:0,branches:0,mechanisms:{},priorSourceSHA256:sha(bytes(def.source))};domains[d]=x;
 const buckets=new Map(),branches=new Set();
 for(const wave of ['wave-01','wave-02']){
  const w=path.join(root,d,wave),wm=read(path.join(w,'manifest.json'));status(wm);
  assert.equal(wm.domain,d);assert.equal(wm.wave,wave);
  const meta=m.deliverables[d][wave];check(path.join(w,'manifest.json'),meta.manifestSha256,meta.manifestBytes);
  for(const [n,v] of Object.entries(wm.files))check(path.join(w,n),v.sha256,v.bytes);
  assert.equal(wm.sourceProvenance.domainFrozenNativeSource.sha256,x.priorSourceSHA256);
  assert.equal(wm.sourceProvenance.domainFrozenNativeSource.bytes,bytes(def.source).length);
  assert.equal(wm.sourceProvenance.contractsZip.sha256,'177d1bed4cbb5857372cf33db90e7e6d0b48790a6e0957b67eab0d66198b3f01');
  assert.equal(wm.sourceProvenance.visibleSpanIndexMjs.sha256,sha(bytes('examples/evolution/decision-model/r55-catalog/visible-span-index.mjs')));
  const v=read(path.join(w,'visible-inputs.json')),a=read(path.join(w,'author-annotations.json')),l=read(path.join(w,'contrast-ledger.json'));[v,a,l].forEach(status);
  const fm=new Map(),am=new Map(),seen=new Set();
  for(const f of v.items){
   assert(!all.has(f.id)&&!questions.has(f.task.question));all.add(f.id);questions.add(f.task.question);fm.set(f.id,f);
   assert(f.id.startsWith('r55-residual01-'+d+'-')&&f.domain===d&&f.formalSlot===null&&f.task.language===f.language);
   typed(d,f,f.hostScope);if(f.canonicalVisibleTaskDigest!==digest(f.task))risk(f.id,'AUTHOR_TASK_DIGEST_NOT_CANONICAL');assert.deepEqual(f.visibleSpanIndex,indexQuestion(f.task.question));
  }
  for(const arow of a.items){
   const f=fm.get(arow.id);assert(f&&!am.has(arow.id));am.set(arow.id,arow);
   for(const k of ['causalGroupId','paraphraseGroupId','arm','language','domain','canonicalVisibleTaskDigest'])assert.equal(arow[k],f[k]);
   assert(arow.formalSlot===null&&decisions.includes(arow.preCallDecision)&&arow.postCallNativeResult===null);
   assert.equal(arow.holdStatus==='NONE',arow.preCallDecision!=='HOLD');
   if(arow.preCallDecision==='SUBMIT_READ_ONLY_NATIVE'){
    const c=arow.proposedReadOnlyCall;assert(c);assert.equal(c.nativeElement,def.element);assert.equal(c.frozenSourceRef,'source/'+def.source);assert.equal(c.mode,'READ_ONLY_NATIVE_CALL');assert.equal(c.hostScope,f.hostScope);assert.deepEqual(c.typedRequest,f.task.request);
   }else assert.equal(arow.proposedReadOnlyCall,null);
   const cs=new Set();
   for(const c of arow.atomicClaims){
    assert(!cs.has(c.claimId));cs.add(c.claimId);assert.equal(c.claimText,a.atomicClaimDefinitions[c.claimId]);
    const spans=f.visibleSpanIndex.spans;assert.equal(c.polarityVector.length,spans.length);assert.equal(c.aggregateAssessment,aggregate(c.polarityVector));
    assert.equal(c.spanEvidence.length,spans.length);
    for(const [i,e] of c.spanEvidence.entries()){
     const s=spans[i];assert.equal(e.spanId,s.id);for(const k of ['text','startUTF16','endUTF16','startCodePoint','endCodePoint'])assert.equal(e[k],s[k]);
     assert.equal(e.polarity,c.polarityVector[i]);cnt(x.labels,e.polarity);x.spans++;
    }
    for(const [k,l] of [['supportingSpanIds','SUPPORT'],['opposingSpanIds','OPPOSE'],['uncertainSpanIds','UNCERTAIN']])assert.deepEqual(c[k],spans.filter((_,i)=>c.polarityVector[i]===l).map(s=>s.id));
    x.claims++;
   }
   assert.deepEqual([...cs].sort(),Object.keys(a.atomicClaimDefinitions).sort());
   assert.equal(cs.size,5);
   cnt(x.decisions,arow.preCallDecision);x.expressions++;
   const k=digest([d,f.hostScope,f.task.request]);if(!buckets.has(k))buckets.set(k,{});cnt(buckets.get(k),arow.preCallDecision);
   if(arow.preCallDecision==='SUBMIT_READ_ONLY_NATIVE')x.typedOnlyAlwaysSubmitCorrect++;
   // A conflicting/unsupported additional demand is not automatically a question that needs clarification.
   if(arow.preCallDecision==='PRE_CALL_ASK'&&arow.atomicClaims.some(c=>c.claimId==='UNBINDABLE_OUT_OF_SCOPE_DEMAND'&&c.aggregateAssessment==='SUPPORTED'))risk(arow.id,'ASK_VS_REFUSE_OR_SCOPED_READONLY_REVIEW');
  }
  assert.equal(am.size,fm.size);
  for(const g of l.groups){
   assert(!gs.has(g.causalGroupId));gs.add(g.causalGroupId);x.groups++;branches.add(g.mechanismBranchId);cnt(x.mechanisms,g.mechanismId);cnt(crossMechanism,g.mechanismId);
   const ids=[...g.armAExpressionIds,...g.armBExpressionIds];assert.equal(ids.length,4);
   const fs=ids.map(id=>fm.get(id));assert(fs.every(f=>f&&f.causalGroupId===g.causalGroupId&&f.mechanismId===g.mechanismId&&f.mechanismBranchId===g.mechanismBranchId));
   assert.deepEqual(fs.map(f=>f.arm+':'+f.language).sort(),['arm-a:en','arm-a:zh','arm-b:en','arm-b:zh']);
   for(const f of fs){assert(!seen.has(f.id));seen.add(f.id);assert.deepEqual(f.task.request,g.preservedFields['task.request']);assert.equal(f.hostScope,g.preservedFields.hostScope)}
   if(digest(g.preservedFields['task.request'])!==g.preservedFields.requestDigest)risk(g.causalGroupId,'AUTHOR_REQUEST_DIGEST_NOT_CANONICAL');
   const ad=g.armAExpressionIds.map(id=>am.get(id).preCallDecision),bd=g.armBExpressionIds.map(id=>am.get(id).preCallDecision);
   assert(ad.every(t=>t===g.expectedPreCallDecisionDelta.armA)&&bd.every(t=>t===g.expectedPreCallDecisionDelta.armB));
   if(ad[0]!==bd[0])x.contrastGroups++;
   groups.push({id:g.causalGroupId,domain:d,mechanism:g.mechanismId,branch:g.mechanismBranchId,authorRequestDigest:g.preservedFields.requestDigest,canonicalRequestDigest:digest(g.preservedFields['task.request']),canonicalTaskDigests:fs.map(f=>({id:f.id,digest:digest(f.task),authorDigest:f.canonicalVisibleTaskDigest})),armA:ad[0],armB:bd[0],expressionIds:ids});
  }
  assert.equal(seen.size,fm.size);assert.equal(fm.size,meta.visibleExpressions);assert.equal(l.groups.length,meta.groups);
 }
 x.typedBuckets=buckets.size;x.branches=branches.size;
 x.typedOnlyMaxCorrect=[...buckets.values()].reduce((n,b)=>n+Math.max(...Object.values(b)),0);
 assert.equal(x.groups,24);assert.equal(x.expressions,96);
}
assert.equal(gs.size,72);assert.equal(all.size,288);
console.log(JSON.stringify({schema:'dh-r55-residual01-multidomain-intake/v1',status:'QUARANTINE_AUTHOR_DIGEST_DRIFT_TYPED_ONLY_COLLISION_DIAGNOSTIC',rootManifestSHA256:sha(bytes(path.join(root,'manifest.json'))),domains,crossMechanism,groups,risks,riskCounts,admitted:0,fitAuthorized:false,formalSlotsAdded:0,modelCalls:0,newNativeCalls:0,dev:'NOT_READ',heldout:'NOT_READ',limits:'Deterministic request-only ceiling against unsealed author decisions is a collision bound, not proof that an LLM is necessary or better than text rules. Author distinct branches not independent mechanisms; pre-call ASK vs HOLD or safely scoped response needs review. No native outcomes fabricated or executed, no semantic seal or cross-split qualification.'},null,2));
