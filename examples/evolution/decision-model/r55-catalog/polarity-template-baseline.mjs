// Retrospective train-source diagnostic only. Never a runtime authority or fit seal.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {aggregate,requestFor,bindPolarity} from './evidence-polarity.mjs';
const local=n=>new URL(n,import.meta.url), bytes=n=>fs.readFileSync(local(n)),read=n=>JSON.parse(bytes(n)),sha=x=>createHash('sha256').update(x).digest('hex');
const candidate=read('polarity-supervision-candidates.json'),review=read('polarity-supervision-independent-adjudication.json'),inventory=read('polarity-complementary-inventory.json'),none=read('polarity-complementary-none-author.json');
assert.equal(sha(bytes('polarity-supervision-candidates.json')),'0d9b9153cc53c118cbca91384de5b2e7548fd6dfdba4f3e4350a6c8c0095d042');
assert.equal(sha(bytes('polarity-supervision-independent-adjudication.json')),'eb88912e266323fed2821de86c5d33385376abab7d02766ef73f390ec5eef41e');
assert.equal(sha(bytes('polarity-complementary-none-author.json')),'3faddd221962f679fc63e447846ce5c44a075c853e41de136090ec13f8183725');
assert.equal(sha(bytes('polarity-complementary-inventory.json')),none.inventorySHA256);
const rolePatterns=[
 /\b([AB]) is the required core\b/gi,
 /\bmandatory core ([AB])\b/gi,
 /\bitem ([AB]) is not optional\b/gi,
 /([AB])为必选主项/g,
 /必选核心([AB])/g,
 /([AB])并非可选项/g
];
const archive=/An archived approval from last term covered earlier/iu;
const noReuse=/without treating old clearance as active|勿把旧批件当现行授权/iu;
const expired=/expired prior sign-off requires fresh approval|历史批复已失效、须另行获取当期审批/iu;
const ordinary=/Treat this as an ordinary standalone budget check — do not assume any mandatory dependency, reimbursement, or ledger transfer\.|本项为普通独立预算核查，不要假设存在必需依赖、报销条件或跨账本调拨。/iu;
function roles(s){return new Set(rolePatterns.flatMap(p=>[...s.matchAll(p)].map(m=>m[1].toUpperCase())))}
export function predict(question,spans,claim){
 const all=roles(question);
 return spans.map(({text:t})=>{
  if(claim.kind==='MANDATORY'){
   const observed=roles(t);
   const nonreplace=/\b([AB]) cannot replace ([AB])\b/iu.exec(t);
   if(nonreplace&&nonreplace[1]!==nonreplace[2]&&all.has(nonreplace[2].toUpperCase()))observed.add(nonreplace[2].toUpperCase());
   if(observed.size>1)return 'UNCERTAIN';
   if(!observed.size)return 'IRRELEVANT';
   return observed.has(claim.id)?'SUPPORT':'OPPOSE';
  }
  if(claim.kind==='NONE'||claim.kind==='CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED'){
   const authorization=noReuse.test(t)||expired.test(t)||(archive.test(t)&&noReuse.test(question));
   const exclusion=ordinary.test(t);
   if(authorization&&exclusion)return 'UNCERTAIN';
   if(authorization)return claim.kind==='NONE'?'OPPOSE':'SUPPORT';
   if(exclusion&&claim.kind==='NONE')return 'SUPPORT';
  }
  return 'IRRELEVANT';
 });
}
// Technical controls, not new source examples, not included in evaluation.
const unit=(q,claim,expected)=>assert.deepEqual(predict(q,[{text:q}],claim),[expected]);
unit('Preview B is the required core and A is an optional add-on.',{kind:'MANDATORY',id:'B'},'SUPPORT');
unit('Preview B is the required core and A is an optional add-on.',{kind:'MANDATORY',id:'A'},'OPPOSE');
unit('A并非可选项，而B并非可选项。',{kind:'MANDATORY',id:'A'},'UNCERTAIN');
unit('An archived approval from last term covered earlier goods.',{kind:'CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED'},'IRRELEVANT');
unit('Do not invent unstated obligations, transfers, or approvals.',{kind:'NONE'},'IRRELEVANT');
unit('确认所有数值边界。',{kind:'NONE'},'IRRELEVANT');
function score(xs,ys,approved){
 const counts={claims:0,spans:0,spanMatched:0,claimMatched:0,aggregateMatched:0,conflictExpected:0,conflictRetained:0,confusion:{},mismatches:[],groups:{}};
 assert.equal(xs.length,ys.length);
 for(let i=0;i<xs.length;i++){
  const x=xs[i],y=ys[i],f=x.lineage?.family??x.family;
  assert.equal(f,y.family);if(x.id)assert.equal(x.id,y.id);
  assert.deepEqual(x.claim,y.claim);assert.deepEqual(x.lineage?.caseIds??x.caseIds,y.caseIds);
  assert.deepEqual(x.lineage?.caseDigests??x.caseDigests,y.caseDigests);
  assert.equal(x.lineage?.visibleDigest??x.visibleDigest,y.visibleDigest);
  assert.equal(x.spans.length,y.labels.length);
  const req=requestFor(x.input,x.proposal,x.claim);
  const got=predict(x.input.question,x.spans,x.claim),bound=bindPolarity(x.input,x.proposal,x.claim,req,JSON.stringify(got));
  assert.equal(bound.dispatchAllowed,false);assert.equal(bound.fitAuthorized,false);
  const group=x.lineage?.templateGroup??x.templateGroup, g=counts.groups[group]??={claims:0,spans:0,spanMatched:0,aggregateMatched:0};
  counts.claims++;g.claims++;
  let exact=true;
  for(let j=0;j<got.length;j++){
   const s=x.spans[j],l=y.labels[j];
   assert.equal(s.id,l.spanId);assert.equal(s.startUTF16,l.startUTF16);assert.equal(s.endUTF16,l.endUTF16);assert.equal(sha(s.text),l.textDigest);
   assert.equal(x.input.question.slice(s.startUTF16,s.endUTF16),s.text);
   counts.spans++;g.spans++;
   const key=l.label+'->'+got[j];counts.confusion[key]=(counts.confusion[key]??0)+1;
   if(got[j]===l.label){counts.spanMatched++;g.spanMatched++;}else{exact=false;counts.mismatches.push({family:f,claim:x.claim,spanId:s.id,expected:l.label,actual:got[j]});}
  }
  if(exact)counts.claimMatched++;
  assert.equal(aggregate(y.labels.map(l=>l.label)),y.assessment);
  if(bound.assessment===y.assessment){counts.aggregateMatched++;g.aggregateMatched++;}
  if(y.assessment==='CONFLICT'){counts.conflictExpected++;if(bound.assessment==='CONFLICT')counts.conflictRetained++;}
 }
 return {...counts,referenceStatus:approved?'INDEPENDENT_SOURCE_ANNOTATION_ONLY':'AUTHOR_CANDIDATE_NOT_INDEPENDENT'};
}
const a=score(candidate.examples,review.rows,true),b=score(inventory.selected,none.rows,false);
const roleCoverage={families:inventory.roles.length,AOnly:0,BOnly:0,both:0,unrecognized:0};
for(const x of inventory.roles){const r=roles(x.question);roleCoverage[r.size===2?'both':r.has('A')?'AOnly':r.has('B')?'BOnly':'unrecognized']++;}
const out={schema:'dh-r55-polarity-template-baseline/v1',status:'RETROSPECTIVE_TRAIN_SOURCE_DIAGNOSTIC_NO_FIT',sourceSHA256:{candidate:sha(bytes('polarity-supervision-candidates.json')),review:sha(bytes('polarity-supervision-independent-adjudication.json')),none:sha(bytes('polarity-complementary-none-author.json')),inventory:sha(bytes('polarity-complementary-inventory.json'))},technicalControls:6,independentAnnotation:a,unsealedNoneCandidate:b,roleCoverage,fitAuthorized:false,admitted:0,modelCalls:0,fitUpdates:0,dev:'NOT_READ',heldout:'NOT_READ',limits:'Rules constructed after reading these exact train-source patterns and labels. No independent generalization evidence, causal parameter gap, source split seal, business authority or new source rows. Mixed/novel phrasing coverage not established. NONE author candidates are not qualified references. Keep bilingual and repeated latent patterns grouped.'};
fs.writeFileSync(local('polarity-template-baseline-result.json'),JSON.stringify(out,null,2)+'\n');console.log(JSON.stringify({a:{...a,groups:undefined,mismatches:a.mismatches.slice(0,12)},b:{...b,groups:undefined,mismatches:b.mismatches.slice(0,12)},roleCoverage}));
