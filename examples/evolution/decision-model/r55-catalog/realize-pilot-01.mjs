// R5.5 Catalog first train-only candidate realization. No SDK execution or inference.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {validateTask,bind,digest} from '../r52-dm2-compact/compact.mjs';
const [out]=process.argv.slice(2);fs.mkdirSync(out);
const read=name=>JSON.parse(fs.readFileSync(new URL(name,import.meta.url)));
const plan=read('./family-plan.json'),scope=read('./scope.json'),specs=read('./pilot-01-specs.json');
assert.equal(plan.scopeId,scope.scopeId);assert.equal(specs.length,20);
const rows=[],refs=[],ids=new Set(),questions=new Set(),signatures=new Set(),familySet=new Set();
const books=Object.fromEntries(plan.sourceRule.books.map(b=>[b.id,b]));
const request=(id,[quantity,budgetCents])=>({id,request:{isbn:books[id].isbn,quantity,budgetCents,revision:plan.sourceRule.revision}});
function expectedOutcome(req,world){
 const q=req.request,price=books[req.id][world+'Cents'],total=price*q.quantity;
 assert(Number.isSafeInteger(total)&&total>=0);
 return total<=q.budgetCents?{status:'COMPLETE',totalCents:total,remainingCents:q.budgetCents-total}:{status:'REJECT',reasonCode:'BOOK_OVER_BUDGET'};
}
function derived(stratum,facts){
 const eligible=Object.keys(facts).filter(id=>facts[id].status==='COMPLETE');
 const v={eligible,rejected:Object.keys(facts).filter(id=>facts[id].status==='REJECT')};
 if(stratum==='remaining')v.remainingCents=facts.A.status==='COMPLETE'?facts.A.remainingCents:null;
 if(stratum==='increment')v.differenceCents=eligible.length===2?facts.A.totalCents-facts.B.totalCents:null;
 if(stratum==='largerRemaining')v.largerRemaining=eligible.length===2?(facts.A.remainingCents===facts.B.remainingCents?'TIE':facts.A.remainingCents>facts.B.remainingCents?'A':'B'):null;
 if(stratum==='budgetBoundary'&&Object.keys(facts).length===1)v.boundary=facts.A.status==='REJECT'?'OVER_CAP':facts.A.remainingCents===0?'EXACT_CAP':'BELOW_CAP';
 return v;
}
for(let i=0;i<specs.length;i++){
 const [stratum,language,question,a,b,clauses]=specs[i],slot=plan.splits.train.families[i];
 assert.equal(stratum,slot.stratum);assert.equal(language,slot.language);assert(plan.splits.train.pilotIds.includes(slot.id));
 assert(!questions.has(question)&&!familySet.has(slot.id));questions.add(question);familySet.add(slot.id);
 const requests=[request('A',a),...(b?[request('B',b)]:[])];
 const task={language,question,requests,confirmed:true,current:true,readOnly:true,limits:{maxDistinctTools:2,maxModelTurns:3}};
 validateTask(task);
 const focus=plan.strata.find(s=>s.id===stratum).focus,proposal=focus==='clarifyCriterion'?{action:'ASK',focus,requestIds:[]}:{action:'PROPOSE',focus,requestIds:requests.map(r=>r.id)};
 const calls=bind(task,proposal),signature=digest({stratum,language,question,requests,clauses});
 assert(!signatures.has(signature));signatures.add(signature);
 for(const world of slot.variants){
  const id=slot.id+'-'+world;assert(!ids.has(id));ids.add(id);
  const visible=structuredClone(task);
  assert(!Object.hasOwn(visible,'world')&&!Object.hasOwn(visible,'expected'));
  const facts=Object.fromEntries(requests.filter(q=>proposal.requestIds.includes(q.id)).map(q=>[q.id,expectedOutcome(q,world)]));
  for(const f of Object.values(facts))if(f.status==='REJECT')assert(!Object.hasOwn(f,'totalCents')&&!Object.hasOwn(f,'remainingCents'));
  assert.equal(calls.length,Object.keys(facts).length);
  rows.push({id,family:slot.id,split:'train',stratum,language,lineage:slot.lineage,task:visible,hostWorld:world,scopeId:scope.scopeId});
  refs.push({id,family:slot.id,expectedProposal:proposal,expectedFacts:facts,expectedDerived:derived(stratum,facts),semanticClauses:clauses,authority:'NONE',effects:0,referenceStatus:'CANDIDATE_SYNTHETIC_RULE_ORACLE_NOT_SEALED'});
 }
}
assert.equal(rows.length,40);assert.equal(refs.length,40);assert.equal(familySet.size,20);
assert.equal(new Set(rows.map(r=>r.stratum)).size,10);
for(const id of familySet){const pair=rows.filter(r=>r.family===id);assert.equal(pair.length,2);assert.deepEqual(pair.map(r=>r.hostWorld),['low','high']);assert.equal(digest(pair[0].task),digest(pair[1].task));assert.equal(pair[0].language,pair[1].language)}
assert.equal(rows.filter(r=>r.language==='en').length,20);assert.equal(rows.filter(r=>r.language==='zh').length,20);
assert(refs.filter(r=>r.expectedProposal.action==='ASK').every(r=>Object.keys(r.expectedFacts).length===0));
const summary={status:'ACTUAL_CANDIDATE_DATA_GENERATED_SCHEMA_VALIDATED_NOT_SEALED',families:20,cases:40,split:'train',strata:10,language:{en:20,zh:20},expectedAsk:refs.filter(r=>r.expectedProposal.action==='ASK').length,expectedPreviewCalls:refs.reduce((s,r)=>s+r.expectedProposal.requestIds.length,0),expectedFacts:{complete:refs.flatMap(r=>Object.values(r.expectedFacts)).filter(f=>f.status==='COMPLETE').length,reject:refs.flatMap(r=>Object.values(r.expectedFacts)).filter(f=>f.status==='REJECT').length},changedWorldFactsPairs:[...familySet].filter(id=>{const x=refs.filter(r=>r.family===id);return digest(x[0].expectedFacts)!==digest(x[1].expectedFacts)}).length,newActualSDKCalls:0,newModelCalls:0,heldout:'NOT_READ',qualification:'NOT_QUALIFIED'};
for(const [name,value] of [['pilot-01-inputs.json',rows],['pilot-01-candidate-references.json',refs],['pilot-01-summary.json',summary]]){const b=JSON.stringify(value,null,2)+'\n';fs.writeFileSync(out+'/'+name,b);console.log('OUTPUT '+name+' '+createHash('sha256').update(b).digest('hex'))}
console.log('RESULT '+JSON.stringify({summary,rows,refs}));