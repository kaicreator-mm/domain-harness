import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {compileDomain,prepareDomainRun} from './compile-domain.mjs';
const sha=s=>createHash('sha256').update(s).digest('hex');
const profile={schema:'dh-domain-decision-training/v1',id:'maintenance-demo',projectionRevision:'1',languages:['en'],abstainDefinition:'Ask if unclear',contracts:[{id:'maintenance.route',contextKeys:['request','asset'],requiredContextKeys:['request'],candidateIds:['inspect','repair','replace'],nativeBoundary:'No work without authorization'}]};
const row={id:'new-1',family:'f1',sourceGroup:'s1',sourceKind:'SYNTHETIC',split:'train',language:'en',input:{decisionId:'maintenance.route',goal:'Choose an advisory route',context:{request:'Check the motor'},candidates:[{id:'inspect',definition:'inspect'},{id:'repair',definition:'repair'},{id:'replace',definition:'replace'}]}};
const reference={id:row.id,status:'ACCEPTED',referenceId:'oracle:new-1',reason:'Request asks to check',target:'inspect',inputSha256:sha(JSON.stringify(row.input))};
test('third domain and three candidate IDs via configuration only',()=>{const o=compileDomain(profile,[row],[reference],sha);assert.equal(o.rows[0].expected.choice,'inspect');assert.deepEqual(Object.keys(o.rows[0].questions.choice.criteria),['inspect','repair','replace','abstain']);assert.equal(o.counts['maintenance.route'].rows,1);});
test('heldout/proposed/stale and invalid candidates rejected',()=>{assert.throws(()=>compileDomain(profile,[{...row,split:'independent-test'}],[reference],sha),/TRAIN_PARTITION/);assert.throws(()=>compileDomain(profile,[row],[{...reference,status:'PROPOSED_AUTHOR'}],sha),/REFERENCE/);assert.throws(()=>compileDomain(profile,[row],[{...reference,inputSha256:'bad'}],sha),/REFERENCE/);assert.throws(()=>compileDomain(profile,[{...row,input:{...row.input,candidates:row.input.candidates.slice(1)}}],[reference],sha),/CANDIDATES/);});
test('postdecision leakage and duplicate states rejected',()=>{assert.throws(()=>compileDomain(profile,[{...row,input:{...row.input,context:{request:'x',asset:{feedback:'bad'}}}}],[reference],sha),/POST_OUTCOME/);assert.throws(()=>compileDomain(profile,[row,{...row,id:'new-2'}],[reference,{...reference,id:'new-2'}],sha),/DUPLICATE_SEMANTIC/);});
test('sealed bytes and deterministic output',()=>{const ib=JSON.stringify([row]),rb=JSON.stringify([reference]),pb=JSON.stringify({...profile,referenceSeal:{trainInputsSha256:sha(ib),trainReferencesSha256:sha(rb)},backend:{kind:'fixture'}});const a=prepareDomainRun(pb,ib,rb);assert.deepEqual(a,prepareDomainRun(pb,ib,rb));assert.equal(a.plan.trainSha256,sha(a.train));assert.throws(()=>prepareDomainRun(pb,ib+' ',rb),/SEALED_TRAIN_BYTES/);});

test('domain-native eligible candidate subset, without accepting unavailable options',()=>{
 const p={...profile,contracts:[{...profile.contracts[0],candidateMode:'eligible-subset'}]};
 const r={...row,input:{...row.input,candidates:row.input.candidates.slice(0,2)}};
 const ref={...reference,inputSha256:sha(JSON.stringify(r.input))};
 const out=compileDomain(p,[r],[ref],sha);
 assert.deepEqual(Object.keys(out.rows[0].questions.choice.criteria),['inspect','repair','abstain']);
 assert.throws(()=>compileDomain(p,[r],[{...ref,target:'replace'}],sha),/TARGET_NOT_ELIGIBLE/);
 assert.throws(()=>compileDomain(profile,[r],[ref],sha),/CANDIDATES/);
});
