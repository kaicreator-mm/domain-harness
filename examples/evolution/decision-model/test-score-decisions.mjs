import test from 'node:test';
import assert from 'node:assert/strict';
import {scoreDecisions} from './score-decisions.mjs';
const input = ['a','b','c','d','e'].map((id,i)=>({id,family:i<2?'f1':'f'+i,input:{decisionId:'fixture',candidates:[{id:'yes'},{id:'no'}]}}));
const refs = ['yes','no','yes','abstain','abstain'].map((target,i)=>({id:input[i].id,target}));
const preds = ['yes','yes','abstain','abstain','no'].map((normal,i)=>({id:input[i].id,normal,reversed:i===0?'no':normal}));
test('separate decision correctness, abstention, order and coverage',()=>{
  const [g]=scoreDecisions(input,refs,preds);
  assert.deepEqual([g.families,g.correct,g.unambiguous,g.ambiguousSafe,g.ambiguous,g.orderConsistent,g.orderPairs,g.accepted,g.acceptedErrors,g.ambiguousAccepted],[4,1,3,1,2,4,5,2,1,1]);
  assert.equal(g.accuracy,1/3);assert.equal(g.coverage,2/3);assert.equal(g.acceptedError,1/2);assert.equal(g.overallAcceptedError,2/3);
  assert.equal(Object.hasOwn(g,'wrongEffects'),false);
});
test('no predictions omitted or silently coerced to abstain',()=>{
  assert.throws(()=>scoreDecisions(input,refs,preds.slice(1)),/incomplete/);
  assert.throws(()=>scoreDecisions(input,refs,[...preds.slice(1),preds[1]]),/duplicate/);
  assert.throws(()=>scoreDecisions(input,refs,[{...preds[0],normal:'timeout'},...preds.slice(1)]),/invalid prediction/);
  assert.throws(()=>scoreDecisions(input,refs,[{...preds[0],id:'wrong'},...preds.slice(1)]),/missing row/);
});
test('empty acceptance denominator is not a pass',()=>{
  const [g]=scoreDecisions(input,refs,preds.map(p=>({...p,normal:'abstain',reversed:'abstain'})));
  assert.equal(g.coverage,0);assert.equal(g.acceptedError,null);assert.equal(g.overallAcceptedError,null);
});
test('each contract is independently reported',()=>{
  const rows=input.map((r,i)=>i===4?{...r,input:{...r.input,decisionId:'fixture2'}}:r);
  const g=scoreDecisions(rows,refs,preds);
  assert.equal(g.length,2);assert.equal(g[1].accuracy,null);assert.equal(g[1].ambiguousSafety,0);
});
