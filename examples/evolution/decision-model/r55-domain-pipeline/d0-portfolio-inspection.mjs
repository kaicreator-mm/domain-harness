import fs from 'node:fs';
import assert from 'node:assert/strict';
import {digest} from './pipeline.mjs';
import {inspectPortfolio} from './portfolio-admission.mjs';
// This is an inspection-only consumer of the existing bounded train artifacts.
// No scoring, fit, execution or authority elevation.
export const domains=Object.freeze({
 repair:'handoff',air:'report',water:'report',workshop:'plan',inventory:'fulfillment',order:'order',
 transport:'route',education:'learning',support:'support',energy:'energy',compliance:'document'
});
const read=(domain,name)=>JSON.parse(fs.readFileSync(new URL('../r55-'+domain+'/'+name,import.meta.url)));
export function createD0Inspection(){
 const portfolio=inspectPortfolio();assert(portfolio.scoreAuthorized===false&&portfolio.fitAuthorized===false&&portfolio.dispatch===false&&portfolio.sealed===false);
 const entries=new Map(),summaries=[];
 for(const [domain,stem] of Object.entries(domains)){
  const admission=portfolio.results.find(d=>d.domain===domain);assert(admission&&!admission.sealed);
  const candidate=new Set(admission.candidateIds),held=new Set(admission.heldIds);
  const train=read(domain,'pilot-03-inputs.json').filter(r=>r.split==='train');
  const expected=train.filter(r=>candidate.has(r.id));assert.equal(expected.length,train.length-train.filter(r=>held.has(r.id)).length);
  const byId=new Map(expected.map(r=>[r.id,r]));
  const result=read(domain,'d0-'+stem+'-result.json');
  assert.equal(result.qualification,'NOT_QUALIFIED');assert.equal(result.semanticScored,0);
  assert.equal(result.modelCalls??result.actualModelCalls,0);assert(result.dispatch!==true);
  const receipts=read(domain,'pilot-03-native-check.json').rows;
  const nativeById=new Map(receipts.map(r=>[r.id,r]));
  const artifacts=new Map(),counts={},languages={};
  for(const a of result.artifacts){
   const row=byId.get(a.caseId);assert(row&&!artifacts.has(a.caseId),'NOT_ADMITTED_TRAIN');
   const raw=nativeById.get(a.caseId);assert(raw);
   const n=raw.normalized??raw.out;
   assert(a.authority==='NONE'&&a.publication==='DRAFT_ONLY'&&a.language===row.task.language);
   assert.equal(a.status,n.status);assert.deepEqual(a.evidence,n.evidence);
   assert.equal(Object.hasOwn(a,'facts'),a.status==='COMPLETE');
   if(a.status==='COMPLETE'){
    if(domain==='repair'){assert.deepEqual(a.facts,{quote:n.facts.quote,ceiling:n.facts.ceiling,ruleId:n.facts.ruleId});assert.equal(a.operationalApproval,'NOT_GRANTED')}
    else assert.deepEqual(a.facts,n.facts);
   }else assert.equal(a.reasonCode,n.reasonCode);
   assert(typeof a.action==='string'&&a.action.length>0&&typeof a.text==='string'&&a.text.length>0);
   const worlds=domain==='repair'||domain==='air';
   assert.equal(a.evidence.requestDigest,worlds?digest([row.hostScope,row.task.request]):digest(row.task.request));
   if(!worlds)assert(/^[a-f0-9]{64}$/.test(a.evidence.worldDigest));
   artifacts.set(a.caseId,a);
   counts[a.status]=(counts[a.status]||0)+1;languages[a.language]=(languages[a.language]||0)+1;
  }
  assert.equal(artifacts.size,expected.length);assert.equal(result.trainCases??result.trainCandidateCases,expected.length);
  assert.deepEqual(counts,result.counts);assert.deepEqual(languages,result.languages);
  const heldTrain=train.length-expected.length;assert.equal(result.heldTrainCases,heldTrain);
  entries.set(domain,artifacts);summaries.push({domain,cases:artifacts.size,heldTrain,counts,languages,negativeFixtures:result.negativeFixtures,resultDigest:digest(result)});
 }
 return Object.freeze({
  inspect(domain,caseId,purpose='INSPECT_CANDIDATE'){
   assert.equal(purpose,'INSPECT_CANDIDATE','UNAUTHORIZED_PURPOSE');
   const a=entries.get(domain)?.get(caseId);assert(a,'NOT_ADMITTED_TRAIN_ARTIFACT');
   return structuredClone(a);
  },
  summary(){return structuredClone({status:'TRAIN_CANDIDATE_D0_PORTFOLIO_INSPECTION_ONLY',domains:summaries,cases:summaries.reduce((n,d)=>n+d.cases,0),heldTrain:summaries.reduce((n,d)=>n+d.heldTrain,0),domainNegativeFixtures:summaries.reduce((n,d)=>n+d.negativeFixtures,0),scoreAuthorized:false,fitAuthorized:false,dispatch:false,qualification:'NOT_QUALIFIED'})}
 });
}
