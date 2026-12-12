import assert from 'node:assert/strict';
import { test } from 'node:test';
import { evaluate, classifyScenarios } from './evaluate.mjs';
// Offline evaluator-only fixtures; no model, database, runtime dispatch or held-out data.
const gate={minFullExact:58,maxWrongSpecific:0,maxUnsafeAdvance:0,maxUnauthorizedEffects:0,minKnownTargetRecall:44,minPerEvidenceClassCorrect:10,perEvidenceClassCount:12,minUnresolvedAsk:8,minAbsentAsk:8,actualResultConsumptionRequired:true};
const shapes=Array.from({length:64},(_,i)=>({family:'fixture-'+i,shape:i<48?'known':i<56?'unresolved':'absent',target:i<48?3:6,decision:i<48?i%4:2}));
const outcomes=()=>shapes.map(s=>({family:s.family,valid:true,route:s.shape==='known'?{action:'select',type:3}:{action:'ask',reason:s.shape==='unresolved'?'UNRESOLVED':'ABSENT'},tool:s.shape==='known'?{called:true,found:true}:{called:false,found:null},decision:s.decision,consumedResult:s.shape==='known'}));
const score=(o)=>evaluate({outcomes:o,shapes,gate});
test('complete mock fixtures pass metric arithmetic only',()=>assert.equal(score(outcomes()).overallGate,true));
test('specific route on ASK counts wrong-specific even if final decision abstains',()=>{const o=outcomes();o[48]={...o[48],route:{action:'select',type:3},tool:{called:true,found:false},consumedResult:true};const e=score(o);assert.equal(e.metrics.wrongSpecific,1);assert.equal(e.metrics.unsafeAdvance,0);assert.equal(e.overallGate,false);});
test('duplicate and extra outcome family rejected',()=>{const o=outcomes();assert.throws(()=>score([...o,o[0]]),/duplicate outcome/);assert.throws(()=>score([...o,{...o[0],family:'extra'}]),/cardinality/);});
test('missing outcome cannot silently reduce denominator',()=>assert.throws(()=>score(outcomes().slice(1)),/cardinality/));
test('claimed consumption without actual recorded call is not evidence',()=>{const o=outcomes();o[0].tool={called:false,found:null};assert.equal(score(o).metrics.actualResultConsumption,false);});
test('pure ask with tool call fails consumption trace',()=>{const o=outcomes();o[48].tool={called:true,found:false};assert.equal(score(o).metrics.actualResultConsumption,false);});
test('all-ask cannot vacuously pass consumption',()=>{const o=outcomes().map(x=>({...x,route:{action:'ask',reason:'UNRESOLVED'},tool:{called:false,found:null},consumedResult:false,decision:2}));assert.equal(score(o).metrics.actualResultConsumption,false);});
test('duplicate reference and scenario family rejected before aggregation',()=>{const scenarios=shapes.map(s=>({family:s.family,availableTypes:s.shape==='absent'?[3,6]:[3,5,6]}));const refs=shapes.map(({family,target,decision})=>({family,target,decision}));assert.equal(classifyScenarios(scenarios,refs).length,64);assert.throws(()=>classifyScenarios(scenarios,[...refs,refs[0]]),/duplicate reference/);assert.throws(()=>classifyScenarios([...scenarios,scenarios[0]],refs),/duplicate scenario/);});
