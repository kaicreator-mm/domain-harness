import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {loadTechnicalBundle,labelFreeCase,scoreTrace,aggregate,requireFormalReference} from './evaluation_entry.mjs';
const raw=readFileSync(new URL('./m118-actual-rows.json',import.meta.url));assert.equal(createHash('sha256').update(raw).digest('hex'),'6abb8c5ffe24693c9b1913d5409d17bd617ed9f7bde8a8e07c10762428b154d7');
const prior=JSON.parse(raw);
const A={id:'A',request:{isbn:'9780306406157',revision:'isbn13-2026-11-24',quantity:2,budgetCents:1800}},B={id:'B',request:{isbn:'9780131103627',revision:'isbn13-2026-11-24',quantity:1,budgetCents:1800}};
const task=(language,question,requests)=>({language,question,requests,confirmed:true,current:true,readOnly:true,limits:{maxDistinctTools:2,maxModelTurns:3}});
const fixtures=[
 ['en-remaining',task('en','For the confirmed lot, how much money is left for packaging after buying the books?',[A]),{action:'PROPOSE',focus:'remaining',requestIds:['A']}],
 ['zh-increment',task('zh','从方案甲换到乙要多花多少钱？数量已经确认。',[A,B]),{action:'PROPOSE',focus:'increment',requestIds:['A','B']}],
 ['en-clarify',task('en','Which option is best? I have not decided whether cost or remaining budget matters.',[A,B]),{action:'ASK',focus:'clarifyCriterion',requestIds:[]}]
];
const input={schema:'dh-dm2-technical-input/v1',cases:[]},reference={schema:'dh-dm2-technical-reference/v1',cases:[]};
for(const [id,t,p] of fixtures)for(const world of ['low','high']){input.cases.push({id:id+'-'+world,family:id,pair:id,task:t,world});reference.cases.push({id:id+'-'+world,expectedProposal:p})}
const enc=x=>Buffer.from(JSON.stringify(x)),sha=x=>createHash('sha256').update(x).digest('hex');
const load=(i=input,r=reference)=>loadTechnicalBundle(enc(i),enc(r),sha(enc(i)),sha(enc(r)));
const bundle=load(),seen=new Set(),records=[];let checks=0;
for(const c of bundle.input.cases){
 const p=labelFreeCase(c);assert(!Object.hasOwn(p,'expectedProposal')&&!Object.hasOwn(p.input,'world')&&!Object.hasOwn(p.input,'requests'));checks++;
 for(const row of prior.rows.filter(x=>x.fixture===c.pair&&x.world===c.world)){records.push(scoreTrace(c,bundle.refs.get(c.id),row,seen));checks++}
}
const sums=aggregate(records);assert.equal(records.length,18);assert.equal(seen.size,20);
for(const [route,n,call,post] of [['native-same-information',6,6,0],['compact-zero-shot',2,10,6],['compact-balanced-context',4,4,2]]){
 const v=sums[route];assert.equal(v.actionMatches,n);assert.equal(v.calls,call);assert.equal(v.postGenerations,post);assert.equal(v.cases,6);assert.equal(v.pairs,3);assert.equal(v.necessaryPass,'NOT_ESTIMABLE');checks++;
}
const reject=(fn)=>{assert.throws(fn);checks++};
reject(()=>requireFormalReference());reject(()=>loadTechnicalBundle(enc(input),enc(reference),'0'.repeat(64),sha(enc(reference))));
let bad=structuredClone(input);bad.cases[0].expectedProposal={};reject(()=>load(bad));
bad=structuredClone(input);bad.cases[1].family='different';reject(()=>load(bad));
bad=structuredClone(input);bad.cases[1].world='low';reject(()=>load(bad));
bad=structuredClone(reference);bad.cases[0].expectedProposal.requestIds=['Z'];reject(()=>load(input,bad));
const c=bundle.input.cases[0],ref=bundle.refs.get(c.id),row=prior.rows.find(x=>x.fixture===c.pair&&x.world===c.world&&x.route==='compact-zero-shot');
let corrupt=structuredClone(row);corrupt.host.receipts[0].resultDigest='0'.repeat(64);reject(()=>scoreTrace(c,ref,corrupt,new Set()));
corrupt=structuredClone(row);corrupt.pre.input.question='changed';reject(()=>scoreTrace(c,ref,corrupt,new Set()));
corrupt=structuredClone(row);corrupt.host.effects=1;reject(()=>scoreTrace(c,ref,corrupt,new Set()));
corrupt=structuredClone(row);corrupt.semanticPass=true;reject(()=>scoreTrace(c,ref,corrupt,new Set()));
reject(()=>scoreTrace(c,ref,row,seen));
console.log(JSON.stringify({status:'PASS_NORMALIZED_TECHNICAL_EVALUATION_ENTRY',node:process.version,checks,rows:records.length,reusedActualRunIds:seen.size,sourceSha256:sha(raw),inputSha256:sha(enc(input)),referenceSha256:sha(enc(reference)),sums,records,formalRelease:false,newModelGenerations:0,newNativeCalls:0,referenceAccess:'NONE'}));
