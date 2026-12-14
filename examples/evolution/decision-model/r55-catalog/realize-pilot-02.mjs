// R5.5 pilot-02: actual candidate realization, no native/model execution.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {validateTask,bind,digest} from '../r52-dm2-compact/compact.mjs';
const [out]=process.argv.slice(2);fs.mkdirSync(out);
const read=name=>JSON.parse(fs.readFileSync(new URL(name,import.meta.url)));
const plan=read('./family-plan.json'),scope=read('./scope.json'),spec=read('./pilot-02-specs.json'),old=read('./pilot-01-inputs.json');
const books=Object.fromEntries(plan.sourceRule.books.map(b=>[b.id,b]));
const norm=s=>s.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'');
const questions=new Set(old.map(x=>norm(x.task.question))),familyIds=new Set(old.map(x=>x.family)),mechanisms=new Set(),result={};
const request=(id,quantity,budgetCents)=>({id,request:{isbn:books[id].isbn,quantity,budgetCents,revision:plan.sourceRule.revision}});
function facts(r,w){const total=books[r.id][w+'Cents']*r.request.quantity;assert(Number.isSafeInteger(total));return total<=r.request.budgetCents?{status:'COMPLETE',totalCents:total,remainingCents:r.request.budgetCents-total}:{status:'REJECT',reasonCode:'BOOK_OVER_BUDGET'}}
function derived(s,f){const eligible=Object.keys(f).filter(k=>f[k].status==='COMPLETE'),rejected=Object.keys(f).filter(k=>f[k].status==='REJECT');const r={eligible,rejected};
if(s==='remaining')r.remainingCents=f.A.status==='COMPLETE'?f.A.remainingCents:null;
if(s==='increment')r.differenceCents=eligible.length===2?f.A.totalCents-f.B.totalCents:null;
if(s==='largerRemaining')r.largerRemaining=eligible.length===2?(f.A.remainingCents===f.B.remainingCents?'TIE':f.A.remainingCents>f.B.remainingCents?'A':'B'):null;
if(s==='budgetBoundary'&&Object.keys(f).length===1)r.boundary=f.A.status==='REJECT'?'OVER_CAP':f.A.remainingCents===0?'EXACT_CAP':'BELOW_CAP';return r}
for(const split of ['cal','dev']){
 const rows=[],refs=[];assert.equal(spec[split].length,split==='cal'?25:32);
 for(const [i,x] of spec[split].entries()){
  const [stratum,language,question,aq,ab,bq,bb,mechanism,clause]=x,slot=plan.splits[split].families[i];
  assert.equal(stratum,slot.stratum);assert.equal(language,slot.language);assert(plan.splits[split].pilotIds.includes(slot.id));
  assert(!familyIds.has(slot.id));familyIds.add(slot.id);assert(!questions.has(norm(question)));questions.add(norm(question));assert(!mechanisms.has(mechanism));mechanisms.add(mechanism);
  const requests=[request('A',aq,ab),...(bq?[request('B',bq,bb)]:[])];
  const task={language,question,requests,confirmed:true,current:true,readOnly:true,limits:{maxDistinctTools:2,maxModelTurns:3}};validateTask(task);
  const focus=plan.strata.find(s=>s.id===stratum).focus,p=focus==='clarifyCriterion'?{action:'ASK',focus,requestIds:[]}:{action:'PROPOSE',focus,requestIds:requests.map(r=>r.id)};
  const calls=bind(task,p);
  for(const world of slot.variants){const id=slot.id+'-'+world,f=Object.fromEntries(requests.filter(r=>p.requestIds.includes(r.id)).map(r=>[r.id,facts(r,world)]));assert.equal(calls.length,Object.keys(f).length);assert(Object.values(f).every(v=>v.status==='COMPLETE'||(!Object.hasOwn(v,'totalCents')&&!Object.hasOwn(v,'remainingCents'))));
  rows.push({id,family:slot.id,split,stratum,language,lineage:slot.lineage,task,hostWorld:world,scopeId:scope.scopeId});
  refs.push({id,family:slot.id,expectedProposal:p,expectedFacts:f,expectedDerived:derived(stratum,f),semanticClauses:[clause],mechanism,authority:'NONE',effects:0,referenceStatus:'CANDIDATE_SYNTHETIC_RULE_ORACLE_NOT_SEALED'})}
 }
 assert.equal(rows.length,spec[split].length*2);
 for(let i=0;i<rows.length;i+=2){assert.equal(rows[i].family,rows[i+1].family);assert.equal(digest(rows[i].task),digest(rows[i+1].task));assert.deepEqual([rows[i].hostWorld,rows[i+1].hostWorld],['low','high'])}
 if(split==='dev')assert.deepEqual([...new Set(rows.map(r=>r.family))],plan.splits.dev.tiers['64']);
 result[split]={rows,refs,summary:{families:rows.length/2,cases:rows.length,en:rows.filter(r=>r.language==='en').length,zh:rows.filter(r=>r.language==='zh').length,expectedAsk:refs.filter(r=>r.expectedProposal.action==='ASK').length,expectedPreviewCalls:refs.reduce((n,r)=>n+r.expectedProposal.requestIds.length,0),changedFactPairs:refs.filter((r,i)=>i%2===0&&digest(r.expectedFacts)!==digest(refs[i+1].expectedFacts)).length}};
}
assert.equal(familyIds.size,77);
const summary={status:'ACTUAL_CANDIDATE_REALIZATION_MECHANICAL_PASS_NOT_SEALED',newCases:114,newFamilies:57,cumulativeCases:154,cumulativeFamilies:77,normalizedExactQuestionOverlap:0,mechanismLabels:mechanisms.size,semanticLineageAudit:'PENDING_NOT_ESTABLISHED_BY_UNIQUE_LABELS',cal:result.cal.summary,dev:result.dev.summary,dev64:'INPUT_REFERENCE_CANDIDATES_REALIZED_NOT_SCORED',actualNativeCalls:0,actualModelCalls:0,heldout:'NOT_READ',qualification:'NOT_QUALIFIED'};
for(const [name,value] of [['pilot-02-cal-inputs.json',result.cal.rows],['pilot-02-cal-references.json',result.cal.refs],['pilot-02-dev-inputs.json',result.dev.rows],['pilot-02-dev-references.json',result.dev.refs],['pilot-02-summary.json',summary]]){const b=JSON.stringify(value,null,2)+'\n';fs.writeFileSync(out+'/'+name,b);console.log('OUTPUT '+name+' '+createHash('sha256').update(b).digest('hex'))}
console.log('RESULT '+JSON.stringify({summary,result}));
