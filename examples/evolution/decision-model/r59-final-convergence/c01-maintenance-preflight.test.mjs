import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {prepareDomainRun,compileDomain} from '../compile-domain.mjs';
const sha=x=>createHash('sha256').update(x).digest('hex');
const choices={inspect:'Inspect before deciding',repair:'Repair if authorized',replace:'Replace if authorized'};
const profile={schema:'dh-domain-decision-training/v1',id:'r59-maintenance-template-preflight',projectionRevision:'1',languages:['en'],abstainDefinition:'Ask for clarification or stop when no eligible requested route',contracts:[{id:'maintenance.route',contextKeys:['request','asset'],requiredContextKeys:['request'],candidateIds:Object.keys(choices),candidateMode:'eligible-subset',nativeBoundary:'Advisory route only; never perform work without native authorization'}],backend:{kind:'fixture',execution:'DEV_ONLY_NO_FIT'}};
// New developer-authored synthetic examples; not independent task references, not real business data.
const specs=[
 ['inspect-1','Inspect the fan first; do not fix it yet','fan',['inspect','repair','replace'],'inspect'],
 ['repair-1','Repair the pump rather than replace it','pump',['inspect','repair','replace'],'repair'],
 ['replace-1','Replace the worn belt; repair is not requested','belt',['inspect','repair','replace'],'replace'],
 ['ambiguous-1','Please deal with the motor somehow','motor',['inspect','repair'],'abstain'],
 ['ineligible-1','Replace the valve, not repair it','valve',['inspect','repair'],'abstain'],
 ['inspect-2','Only inspect the compressor for now','compressor',['repair','inspect'],'inspect']
];
const rows=specs.map(([id,request,asset,ids])=>({id:'r59-'+id,family:'family-'+id,sourceGroup:'synthetic-'+id,sourceKind:'SYNTHETIC_DEV',split:'train',language:'en',input:{decisionId:'maintenance.route',goal:'Choose advisory route only',context:{request,asset},candidates:ids.map(id=>({id,definition:choices[id]}))}}));
const refs=rows.map((r,i)=>({id:r.id,status:'ACCEPTED',referenceId:'dev-authored:'+r.id,reason:'Explicit synthetic expected advisory route; not an independent seal',target:specs[i][4],inputSha256:sha(JSON.stringify(r.input))}));
const clone=x=>structuredClone(x);
const run=(rs=rows,rf=refs,p=profile)=>compileDomain(p,rs,rf,sha);
test('new six-row maintenance config compiles without compiler changes',()=>{let o=run();assert.equal(o.rows.length,6);assert.deepEqual(o.rows.map(x=>x.expected.choice),specs.map(x=>x[4]));assert.deepEqual(o.counts['maintenance.route'].labels,{inspect:2,repair:1,replace:1,abstain:2});assert.equal(Object.hasOwn(o.rows[4].questions.choice.criteria,'replace'),false)});
test('eligible subset excludes target and candidate permutation keeps semantic IDs',()=>{let rs=clone(rows),rf=clone(refs);rs[0].input.candidates.reverse();rf[0].inputSha256=sha(JSON.stringify(rs[0].input));assert.equal(run(rs,rf).rows[0].expected.choice,'inspect');rf[4].target='replace';assert.throws(()=>run(rs,rf),/TARGET_NOT_ELIGIBLE/)});
test('same semantic state with reordered candidates is rejected',()=>{let rs=clone(rows),rf=clone(refs);let r=clone(rs[0]);r.id='duplicate';r.input.candidates.reverse();rs.push(r);rf.push({...rf[0],id:r.id,inputSha256:sha(JSON.stringify(r.input))});assert.throws(()=>run(rs,rf),/DUPLICATE_SEMANTIC_STATE/)});
test('split, unaccepted reference, stale bytes, nested outcome fail closed',()=>{let rs=clone(rows),rf=clone(refs);rs[0].split='independent-test';assert.throws(()=>run(rs,rf),/TRAIN_PARTITION/);rf[0].status='PROPOSED_AUTHOR';assert.throws(()=>run(rows,rf),/REFERENCE_REQUIRED/);rf=clone(refs);rf[0].inputSha256='stale';assert.throws(()=>run(rows,rf),/REFERENCE_REQUIRED/);rs=clone(rows);rs[0].input.context.asset={feedback:'bad'};assert.throws(()=>run(rs,refs),/POST_OUTCOME_INPUT/)});
test('sealed bytes deterministic plan; byte mutation rejected',()=>{let i=JSON.stringify(rows),r=JSON.stringify(refs),p=JSON.stringify({...profile,referenceSeal:{trainInputsSha256:sha(i),trainReferencesSha256:sha(r),authority:'DEV_FIXTURE_ONLY'}});let a=prepareDomainRun(p,i,r),b=prepareDomainRun(p,i,r);assert.deepEqual(a,b);assert.equal(a.plan.trainRows,6);assert.equal(a.plan.families,6);assert.equal(a.plan.trainSha256,sha(a.train));assert.throws(()=>prepareDomainRun(p,i+' ',r),/SEALED_TRAIN_BYTES/);console.log('PLAN_SHA256='+sha(JSON.stringify(a.plan))+' TRAIN_SHA256='+a.plan.trainSha256)});
