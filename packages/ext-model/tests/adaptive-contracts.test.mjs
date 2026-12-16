import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {pinAdaptiveProfile,pinAdaptiveManifest,pinAdaptivePlan,pinAdaptiveFeedback,pinAdaptiveDerivation,tabularRuntimeSha256,relationalRuntimeSha256,temporalRuntimeSha256} from '../dist/index.js';

const hash=b=>createHash('sha256').update(b).digest('hex');
const H=s=>hash(s);
const profile={
 domain:'contract-test',revision:'1',inputSchema:'task',outputSchema:'decision',finalRole:'policy',finalAssessment:'policy',
 authorityRef:H('authority'),guardRef:H('guard'),allowedModelScopes:['scope'],
 projections:[
  {id:'task',revisionSha256:H('task projection'),inputSchemas:['task'],outputSchema:'features',workUnits:2,wallMs:1},
  {id:'compose',revisionSha256:H('compose projection'),inputSchemas:['task','estimate'],outputSchema:'policy-features',workUnits:3,wallMs:1}
 ],
 assessments:[
  {id:'state',role:'state-estimation',outputSchema:'estimate',metric:'error',direction:'min',threshold:.5,minCoverage:.9,populationSha256:H('state pop'),calibrationSplitSha256:H('state cal'),populationCount:10,aggregation:'full-population'},
  {id:'policy',role:'policy',outputSchema:'decision',metric:'utility',direction:'max',threshold:.5,minCoverage:.9,populationSha256:H('policy pop'),calibrationSplitSha256:H('policy cal'),populationCount:10,aggregation:'full-population'}
 ],recipeRefs:[H('recipe')],budget:{calls:20,steps:30,workUnits:2000000,wallMs:10000},guardWorkUnits:2,guardWallMs:1
};
const limits={requestBytes:256,responseBytes:256,timeoutMs:30,artifactBytes:1024,runtimeBytes:4096,workUnits:100};
const res={calls:2,steps:2,workUnits:104,wallMs:30};
const cal=(p,id)=>{const a=p.value.assessments.find(x=>x.id===id);return {evidenceRef:H(id+' evidence'),populationSha256:a.populationSha256,splitSha256:a.calibrationSplitSha256,assessmentId:id,total:10,covered:10,value:a.direction==='min'?.2:.8,measuredWallMs:4,measuredWorkUnits:50};};
const model=(p,id,role,assessmentId,inputSchema,outputSchema)=>({kind:'dm1',id,profileRef:p.ref,role,inputSchema,outputSchema,assessmentId,projectionId:inputSchema==='features'?'task':'compose',eligibility:'calibrated',calibration:cal(p,assessmentId),reservation:res,identity:{id,revision:'1',architecture:'open-new-architecture',schema:'test-artifact',scope:'scope',recipe:'test',artifactSha256:H(id),runtimeSha256:H('runtime')},limits,roleWorkUnits:1});
function setup(){
 const p=pinAdaptiveProfile(profile),state=model(p,'state','state-estimation','state','features','estimate'),policy=model(p,'policy','policy','policy','policy-features','decision'),dm0={kind:'dm0',id:'dm0',profileRef:p.ref,role:'policy',inputSchema:'features',outputSchema:'decision',assessmentId:'policy',projectionId:'task',eligibility:'calibrated',calibration:cal(p,'policy'),reservation:{calls:1,steps:1,workUnits:5,wallMs:3},implementationSha256:H('deterministic')};
 const m=pinAdaptiveManifest(p,[state,policy,dm0]),ref=id=>m.value.candidates.find(x=>x.value.id===id).ref;
 const raw={profileRef:p.ref,manifestRef:m.ref,inputDigest:H('input'),factsRef:H('facts'),authorityRef:p.value.authorityRef,guardRef:p.value.guardRef,mode:'scoped',budget:{calls:12,steps:12,workUnits:500,wallMs:100},steps:[{id:'estimate',candidateRef:ref('state'),projectionId:'task',sources:['$task']},{id:'decide',candidateRef:ref('policy'),projectionId:'compose',sources:['$task','estimate']}],fallback:{when:['abstain','unavailable'],steps:[{id:'fallback',candidateRef:ref('dm0'),projectionId:'task',sources:['$task']}]}};
 return {p,m,raw,state,policy,dm0};
}
test('R3 shared contract: canonical immutable profile and open architecture',()=>{
 const {p,m,state,policy,dm0}=setup();
 assert.equal(pinAdaptiveProfile(Object.fromEntries(Object.entries(profile).reverse())).ref,p.ref);
 assert.equal(pinAdaptiveManifest(p,[dm0,policy,state]).ref,m.ref);
 assert(Object.isFrozen(p.value.projections[0].inputSchemas));assert(Object.isFrozen(m.value.candidates[0].value));
 assert.equal(m.value.candidates.filter(c=>c.value.kind==='dm1').length,2);
});
test('profile rejects nonfinite, invalid refs, duplicates, unsafe JSON',()=>{
 for(const bad of [
  {...profile,authorityRef:'invalid'},
  {...profile,guardWorkUnits:profile.budget.workUnits},
  {...profile,assessments:[{...profile.assessments[0],threshold:Infinity},profile.assessments[1]]},
  {...profile,projections:[profile.projections[0],profile.projections[0]]},
  {...profile,finalRole:'operator'},
  {...profile,extra:true}
 ]) assert.throws(()=>pinAdaptiveProfile(bad));
 const x={...profile};Object.defineProperty(x,'revision',{enumerable:true,get(){throw Error('getter ran');}});
 assert.throws(()=>pinAdaptiveProfile(x),/ADAPTIVE_PROPERTY/);
});
test('manifest rejects incompatible scope, identity, population, coverage and reservation',()=>{
 const {p,state,policy}=setup();
 for(const bad of [
  {...state,identity:{...state.identity,scope:'wrong'}},
  {...state,identity:{...state.identity,artifactSha256:'no'}},
  {...state,outputSchema:'wrong'},
  {...state,projectionId:'compose'},
  {...state,profileRef:H('other profile')},
  {...state,calibration:{...state.calibration,populationSha256:H('other pop')}},
  {...state,calibration:{...state.calibration,total:9,covered:9}},
  {...state,calibration:{...state.calibration,covered:8}},
  {...state,calibration:{...state.calibration,value:.7}},
  {...state,calibration:{...state.calibration,value:NaN}},
  {...state,reservation:{...res,workUnits:103}},{...state,reservation:{...res,calls:1}},
  {...state,reservation:{...res,wallMs:29}},
  {...state,calibration:null}
 ]) assert.throws(()=>pinAdaptiveManifest(p,[bad,policy]));
 assert.throws(()=>pinAdaptiveManifest(p,[state,state]),/ADAPTIVE_DUPLICATE/);
});
test('bounded composition and DM0 fallback: exact pinned plan, immutable input',()=>{
 const {p,m,raw}=setup();
 const plan=pinAdaptivePlan(p,m,raw),ref=plan.ref;raw.steps[0].id='mutated';
 assert.equal(plan.value.steps[0].id,'estimate');assert.equal(plan.ref,ref);
 assert.equal(plan.value.fallback.steps[0].id,'fallback');
});
test('plan rejects wrong authority, stale pin, cycles/forward refs, bad transform, dead steps, illegal fallback and aggregate resource overrun',()=>{
 const {p,m,raw}=setup();
 for(const bad of [
  {...raw,authorityRef:H('other')},{...raw,guardRef:H('other')},{...raw,manifestRef:H('stale')},
  {...raw,steps:[{...raw.steps[0],sources:['decide']},raw.steps[1]]},
  {...raw,steps:[raw.steps[0],{...raw.steps[1],sources:['estimate','$task']}]},
  {...raw,steps:[raw.steps[0],{...raw.steps[1],projectionId:'task'}]},
  {...raw,steps:[raw.steps[0],{...raw.steps[0],id:'dead'},raw.steps[1]]},
  {...raw,steps:[raw.steps[0]]},
  {...raw,fallback:{...raw.fallback,when:['rejected']}},
  {...raw,budget:{...raw.budget,workUnits:220}},
  {...raw,budget:{...raw.budget,wallMs:63}},
  {...raw,budget:{...raw.budget,calls:4}}
 ]) assert.throws(()=>pinAdaptivePlan(p,m,bad));
 assert.throws(()=>pinAdaptivePlan(p,{...m,ref:H('bad')},raw),/ADAPTIVE_PIN/);
});
test('exploratory candidate is never silently admitted as calibrated',()=>{
 const {p,state,policy,dm0,raw}=setup();
 const m=pinAdaptiveManifest(p,[{...state,eligibility:'exploratory',calibration:null},policy,dm0]);
 const r=m.value.candidates.find(c=>c.value.id==='state').ref;
 const v={...raw,manifestRef:m.ref,steps:[{...raw.steps[0],candidateRef:r},raw.steps[1]]};
 assert.throws(()=>pinAdaptivePlan(p,m,v),/ADAPTIVE_STEP_CANDIDATE/);
 assert(pinAdaptivePlan(p,m,{...v,mode:'exploratory'}).ref);
});
test('actual-feedback shape binds exact run/plan/profile/manifest, dedupes conflicting content, separates unverified outcomes',()=>{
 const {p,m,raw}=setup(),pl=pinAdaptivePlan(p,m,raw);
 const f={runRef:'run-1',planRef:pl.ref,profileRef:p.ref,manifestRef:m.ref,inputDigest:raw.inputDigest,factsRef:raw.factsRef,observationRef:H('observation'),status:'COMPLETE',verified:true,quality:.4,assessmentId:'policy',actualCalls:3,actualWorkUnits:100,actualWallMs:4,primarySteps:['estimate','decide'],fallbackSteps:[],fallbackReason:null};
 const a=pinAdaptiveFeedback(p,m,pl,f),b=pinAdaptiveFeedback(p,m,pl,{...f,quality:.3});
 assert.equal(a.value.dedupeKey,b.value.dedupeKey);assert.notEqual(a.ref,b.ref);assert(a.value.withinReservedBudget);
 assert.equal(pinAdaptiveFeedback(p,m,pl,{...f,actualWorkUnits:999}).value.withinReservedBudget,false);
 assert(pinAdaptiveFeedback(p,m,pl,{...f,primarySteps:['estimate'],fallbackSteps:['fallback'],fallbackReason:'abstain'}).ref);
 for(const bad of [{...f,planRef:H('wrong')},{...f,inputDigest:H('other input')},{...f,manifestRef:H('other manifest')},{...f,verified:false},{...f,status:'FAILED'},{...f,actualWallMs:-1},{...f,primarySteps:['decide']},{...f,primarySteps:['estimate'],fallbackSteps:['fallback'],fallbackReason:'rejected'},{...f,primarySteps:[],fallbackSteps:['fallback'],fallbackReason:'abstain'}])assert.throws(()=>pinAdaptiveFeedback(p,m,pl,bad));
 assert.equal(pinAdaptiveFeedback(p,m,pl,{...f,status:'UNKNOWN',verified:false,quality:null}).value.quality,null);
 const d={profileRef:p.ref,feedbackRef:a.ref,datasetSha256:H('dataset'),admissionRef:H('admission'),recipeRef:H('recipe'),projectionId:'task',gap:'quality',families:{train:['t1','t2'],calibration:['c1'],evaluation:['e1'],future:['f1']},limits:{cpuMs:1000,memoryBytes:1048576,artifactBytes:1024}};
 assert(pinAdaptiveDerivation(p,a,d).ref);
 const unverified=pinAdaptiveFeedback(p,m,pl,{...f,status:'UNKNOWN',verified:false,quality:null});
 assert.throws(()=>pinAdaptiveDerivation(p,unverified,{...d,feedbackRef:unverified.ref}),/ADAPTIVE_DERIVATION_UNVERIFIED_QUALITY/);
 for(const bad of [{...d,feedbackRef:b.ref},{...d,recipeRef:H('unapproved')},{...d,families:{...d.families,evaluation:['t1']}},{...d,families:{...d.families,future:[]}},{...d,limits:{...d.limits,cpuMs:0}}])assert.throws(()=>pinAdaptiveDerivation(p,a,bad));
});
test('R2 actual portable inventory: verify data-only weights, 56 originals + 2 compatible identities, admit all as technical exploratory descriptors only',()=>{
 const dir=new URL('../../../examples/evolution/v01111/dm1/pool/',import.meta.url);
 const raw=readFileSync(new URL('manifest.json',dir)),m=JSON.parse(raw);
 assert.equal(hash(raw),'e675eb8bd0dbda480bb6828b530402f83757a36f9bfd1824e7a115e08013c72a');
 const encoded=m.bundle.parts.map(x=>{const s=readFileSync(new URL(x.name,dir),'ascii').trim();assert.equal(hash(s),x.sha256);return s;}).join('');
 const compressed=Buffer.from(encoded,'base64');assert.equal(hash(compressed),m.bundle.compressedSha256);
 const decoded=gunzipSync(compressed,{maxOutputLength:2*1024*1024});assert.equal(hash(decoded),m.bundle.rawSha256);const weights=JSON.parse(decoded);
 assert.equal(m.entries.length,58);assert.equal(Object.keys(weights).length,58);
 assert.equal(m.entries.filter(e=>e.provenance==='RECOVERED_ORIGINAL').length,56);assert.equal(m.entries.filter(e=>e.provenance==='NEW_COMPATIBLE_REPLACEMENT').length,2);
 assert.equal(m.originalUnrecovered.length,2);for(const e of m.originalUnrecovered){assert.equal(e.status,'HOLD_UNRECOVERED');assert(!Object.hasOwn(weights,e.artifactSha256));}
 const identities=new Set(),groups=new Map();
 for(const e of m.entries){
  const i=e.identity;assert.equal(hash(weights[i.artifactSha256]),i.artifactSha256);assert(!identities.has(i.artifactSha256));identities.add(i.artifactSha256);
  const runtime=i.schema==='dm1-temporal-risk/v1'?temporalRuntimeSha256():['dm1-set-ranking/v1','dm1-topology-dependency/v1'].includes(i.schema)?relationalRuntimeSha256():tabularRuntimeSha256();
  assert.equal(runtime,i.runtimeSha256);
  const key=JSON.stringify([i.scope,i.schema,e.featureWidth??null]);
  if(!groups.has(key))groups.set(key,[]);
  groups.get(key).push(e);
 }
 const nativeLimits={requestBytes:32768,responseBytes:32768,timeoutMs:1500,artifactBytes:1048576,runtimeBytes:1048576,workUnits:524288};
 let pinned=0;
 for(const group of groups.values()){
  const i=group[0].identity,role=i.schema==='dm1-b-exposed-duration-cap-tree/v1'?'policy':'operator';
  const inputSchema='technical/'+i.schema+'/'+String(group[0].featureWidth??'structured'),outputSchema='technical/'+i.schema+'/output';
  const p=pinAdaptiveProfile({...profile,domain:i.scope,inputSchema,outputSchema,finalRole:role,finalAssessment:'technical',
   allowedModelScopes:[i.scope],projections:[{...profile.projections[0],inputSchemas:[inputSchema],outputSchema:inputSchema}],
   assessments:[{...profile.assessments[1],id:'technical',role,outputSchema}]});
  const cs=group.map(e=>({...model(p,e.identity.id,role,'technical',inputSchema,outputSchema),projectionId:'task',identity:e.identity,limits:nativeLimits,roleWorkUnits:1,reservation:{calls:2,steps:2,workUnits:524546,wallMs:1500},eligibility:'exploratory',calibration:null}));
  const manifest=pinAdaptiveManifest(p,cs);assert.equal(manifest.ref,pinAdaptiveManifest(p,[...cs].reverse()).ref);
  assert.equal(manifest.value.candidates.length,group.length);pinned+=group.length;
 }
 assert.equal(identities.size,58);assert.equal(pinned,58);
 console.log(JSON.stringify({status:'AC00_R2_INVENTORY_CONTRACT_PASS',assets:58,recovered:56,replacements:2,unrecovered:2,technicalGroups:groups.size,actualRuntimeHashes:true,calibrationClaims:0}));
});
