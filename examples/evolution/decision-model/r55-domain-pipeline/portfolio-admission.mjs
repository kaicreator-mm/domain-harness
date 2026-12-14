import fs from 'node:fs';
import assert from 'node:assert/strict';
import {digest,inspect} from './pipeline.mjs';
import {inspectCandidates} from '../r55-catalog/candidate-admission.mjs';
const read=(dir,n)=>JSON.parse(fs.readFileSync(new URL('../'+dir+'/'+n,import.meta.url)));
const config=[['repair',false],['air',false],['water',true],['workshop',true],['inventory',true],['order',true],['transport',true],['education',true],['support',true],['energy',true],['compliance',true]];
// Local candidate-only consumer. Never accept caller-provided overlay, reference or purpose escalation.
export function inspectPortfolio(purpose='INSPECT_CANDIDATE'){
 assert.equal(purpose,'INSPECT_CANDIDATE','UNAUTHORIZED_PORTFOLIO_PURPOSE');
 const overlay=read('r55-domain-pipeline','portfolio-pair-disposition.json'),results=[];
 assert.equal(overlay.status,'IMPLEMENTER_REDUNDANCY_HOLD_NOT_SEALED');assert.equal(overlay.dispatch,false);
 const cat='r55-catalog',rows=['pilot-01-inputs.json','pilot-02-cal-inputs.json','pilot-02-dev-inputs.json','pilot-03-train-inputs.json','pilot-04-inputs.json'].flatMap(n=>read(cat,n));
 const c=inspectCandidates(read(cat,'family-plan.json'),rows,read(cat,'semantic-review-hold-05.json'));
 results.push({domain:'catalog',raw:rows.length,held:c.excludedIds.length,candidates:c.candidateIds.length,candidateIds:c.candidateIds,heldIds:c.excludedIds,dev64:c.dev64,sealed:false});
 assert.equal(overlay.domains.length,config.length);assert.equal(new Set(overlay.domains.map(d=>d.domain)).size,config.length);
 for(const [key,hasWorld] of config){
  const dir='r55-'+key,bs=['pilot-01-','pilot-02-','pilot-03-'],inputs=bs.flatMap(p=>read(dir,p+'inputs.json')),refs=bs.flatMap(p=>read(dir,p+'references.json')),worlds=hasWorld?Object.assign({},...bs.map(p=>read(dir,p+'host-worlds.json'))):undefined;
  const plan=read(dir,'family-plan.json'),full=inspect(plan,inputs,refs,worlds),d=overlay.domains.find(x=>x.domain===key);assert(d&&d.rawCases===full.cases&&d.dispatch===false);
  const held=new Set(d.heldCases);assert.equal(held.size,d.heldCases.length);const byId=new Map(inputs.map(x=>[x.id,x]));
  for(const id of held){const x=byId.get(id);assert(x,'UNKNOWN_HOLD');assert(inputs.filter(r=>r.family===x.family).every(r=>held.has(r.id)),'PARTIAL_PAIR_HOLD')}
  const retained=inputs.filter(r=>!held.has(r.id)),rr=refs.filter(r=>!held.has(r.id)),ww=worlds?Object.fromEntries(Object.entries(worlds).filter(([id])=>!held.has(id))):undefined;
  const sub=inspect(plan,retained,rr,ww);assert.equal(sub.cases,d.candidateCases);assert.equal(sub.sealed,false);
  results.push({domain:key,raw:full.cases,held:held.size,candidates:sub.cases,candidateIds:retained.map(x=>x.id),heldIds:[...held],sealed:false});
 }
 assert.equal(results.reduce((n,x)=>n+x.held,0),338+overlay.heldCases);
 return {status:'CANDIDATE_ONLY_HOLDS_ENFORCED',results,raw:results.reduce((n,x)=>n+x.raw,0),held:results.reduce((n,x)=>n+x.held,0),candidates:results.reduce((n,x)=>n+x.candidates,0),scoreAuthorized:false,fitAuthorized:false,dispatch:false,sealed:false};
}
export function requirePortfolioCandidate(domain,id,purpose='INSPECT_CANDIDATE'){
 const r=inspectPortfolio(purpose),d=r.results.find(x=>x.domain===domain);assert(d&&d.candidateIds.includes(id),'CASE_NOT_ADMITTED_FOR_INSPECTION');return {domain,id,authority:'NONE',purpose};
}
