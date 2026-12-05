import test from 'node:test';
import assert from 'node:assert/strict';
import {summarizeDomain} from './summarize-domain.mjs';
const profile={contracts:[{id:'maintenance.route'}],languages:['en','zh']};
const inputs=['a','b','c','d'].map((id,i)=>({id,family:i<2?'contrast':'f'+i,language:i<2?'en':'zh',input:{decisionId:'maintenance.route',candidates:[{id:'inspect'},{id:'repair'},{id:'replace'}]}}));
const refs=['inspect','repair','abstain','replace'].map((target,i)=>({id:inputs[i].id,target,category:i<2?'context-pair':'other'}));
const preds=refs.map((r,i)=>({id:r.id,normal:r.target,reversed:i===1?'inspect':r.target}));
test('both candidate orders and full context pair metrics reported for new domain',()=>{
 const result=summarizeDomain(profile,inputs,refs,preds),c=result.results['maintenance.route'];
 assert.equal(c.orders.normal.accuracy,1);assert.equal(c.orders.reversed.accuracy,2/3);
 assert.equal(c.orders.normal.contextPairRate,1);assert.equal(c.orders.reversed.contextPairRate,0);
 assert.equal(c.orders.reversed.languages.en.accuracy,0.5);assert.equal(c.orders.normal.languages.zh.ambiguousSafety,1);
 assert.equal(c.orderConsistency,0.75);assert.equal(result.quality,'NOT_QUALIFIED');
});
test('unknown language and incomplete context pair fail',()=>{
 assert.throws(()=>summarizeDomain(profile,[{...inputs[0],language:'fr'},...inputs.slice(1)],refs,preds),/LANGUAGE_SCOPE/);
 assert.throws(()=>summarizeDomain(profile,inputs,[{...refs[0],category:'other'},...refs.slice(1)],preds),/CONTEXT_PAIR/);
});
test('missing language stays null, not a pass',()=>{
 const p={...profile,languages:['en','zh','my']};
 assert.equal(summarizeDomain(p,inputs,refs,preds).results['maintenance.route'].orders.normal.languages.my,null);
});
