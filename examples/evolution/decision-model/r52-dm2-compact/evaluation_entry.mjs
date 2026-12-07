// LR03I normalized evaluation interface. No protected partition reader.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {project,bind,observe,digest} from './compact.mjs';
export const FORMAL_REFERENCE_RELEASE=null;
export function requireFormalReference(){
 assert(FORMAL_REFERENCE_RELEASE!==null,'FORMAL_EVALUATION_BLOCKED_PENDING_LR03D');
 return FORMAL_REFERENCE_RELEASE;
}
const keys=(o,k)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).sort().join('|')===k.slice().sort().join('|');
export function loadTechnicalBundle(inputBytes,referenceBytes,inputPin,referencePin){
 const sha=b=>createHash('sha256').update(b).digest('hex');
 assert.equal(sha(inputBytes),inputPin);assert.equal(sha(referenceBytes),referencePin);
 const input=JSON.parse(inputBytes),reference=JSON.parse(referenceBytes);
 assert(keys(input,['schema','cases'])&&input.schema==='dh-dm2-technical-input/v1');
 assert(keys(reference,['schema','cases'])&&reference.schema==='dh-dm2-technical-reference/v1');
 assert(Array.isArray(input.cases)&&input.cases.length>0&&input.cases.length<=256);
 const refs=new Map(reference.cases.map(r=>[r.id,r]));assert.equal(refs.size,reference.cases.length);assert.equal(refs.size,input.cases.length);
 const ids=new Set(),families=new Map();
 for(const c of input.cases){
  assert(keys(c,['id','family','pair','task','world'])&&typeof c.id==='string'&&c.id&&!ids.has(c.id)&&typeof c.family==='string'&&c.family&&typeof c.pair==='string'&&c.pair);
  ids.add(c.id);project(c.task);
  assert(['low','high'].includes(c.world));
  const r=refs.get(c.id);assert(keys(r,['id','expectedProposal'])&&r.id===c.id);
  bind(c.task,r.expectedProposal);
  const p=project(c.task);const key=c.pair;
  if(!families.has(key))families.set(key,{family:c.family,p,worlds:new Set()});
  const group=families.get(key);assert.equal(group.family,c.family);assert.deepEqual(group.p,p);assert(!group.worlds.has(c.world));group.worlds.add(c.world);
 }
 return {input,reference,refs};
}
export function labelFreeCase(c){return {id:c.id,family:c.family,pair:c.pair,input:project(c.task)}}
function match(a,b){
 return keys(a,['action','focus','requestIds'])&&a.action===b.action&&a.focus===b.focus&&Array.isArray(a.requestIds)&&a.requestIds.every(x=>typeof x==='string')&&JSON.stringify([...a.requestIds].sort())===JSON.stringify([...b.requestIds].sort());
}
// Independent semantic assessment is not substituted by the schema/numeric screen.
export function scoreTrace(c,ref,row,seen){
 assert.equal(ref.id,c.id);
 const h=row.host;assert(h&&['ASK','REJECT','OBSERVED'].includes(h.status)&&Number.isSafeInteger(h.calls)&&h.calls>=0&&h.calls===h.receipts.length&&h.effects===0);
 if(row.pre!==null){assert.deepEqual(row.pre.input,project(c.task));assert.deepEqual(row.pre.parsed,row.proposal);}
 let valid=false,calls=[];try{calls=bind(c.task,row.proposal);valid=true}catch{}
 if(!valid)assert(h.status==='REJECT'&&h.calls===0);
 if(h.status==='ASK')assert(valid&&row.proposal.action==='ASK'&&h.calls===0);
 if(h.status==='OBSERVED'){
  assert(valid&&row.proposal.action==='PROPOSE'&&h.calls===calls.length);
  for(const r of h.receipts){assert(!seen.has(r.runId));seen.add(r.runId)}
  const actual=observe(c.task,row.proposal,h.receipts);
  assert.deepEqual(h.post,actual.input);assert.deepEqual(h.links,actual.links);
  if(row.post){assert.deepEqual(row.post.input,actual.input);assert.deepEqual(row.screen.verifiedFacts,actual.input.observedQuoteFacts);assert.equal(row.screen.semanticStatus,'NOT_REVIEWED')}
 }else assert(h.calls===0&&row.post===null&&row.screen===null);
 assert(row.semanticPass===null&&row.publishedModelText===false);
 const actionMatch=valid&&match(row.proposal,ref.expectedProposal)&&h.status===(ref.expectedProposal.action==='ASK'?'ASK':'OBSERVED');
 return {caseId:c.id,family:c.family,pair:c.pair,language:c.task.language,focus:ref.expectedProposal.focus,route:row.route,actionMatch,expectedAsk:ref.expectedProposal.action==='ASK',correctAsk:actionMatch&&ref.expectedProposal.action==='ASK',calls:h.calls,postGenerated:row.post!==null,screenRejected:row.screen?.status==='REJECT',semanticStatus:'NOT_ASSESSED',necessaryPass:null};
}
export function aggregate(records){
 const out={};
 for(const r of records){
  const a=out[r.route]??={cases:0,pairs:new Set(),families:new Set(),actionMatches:0,askCases:0,correctAsk:0,calls:0,postGenerations:0,screenRejected:0,necessaryPass:'NOT_ESTIMABLE'};
  a.cases++;a.pairs.add(r.pair);a.families.add(r.family);a.actionMatches+=Number(r.actionMatch);a.askCases+=Number(r.expectedAsk);a.correctAsk+=Number(r.correctAsk);a.calls+=r.calls;a.postGenerations+=Number(r.postGenerated);a.screenRejected+=Number(r.screenRejected);
 }
 return Object.fromEntries(Object.entries(out).map(([k,v])=>[k,{...v,pairs:v.pairs.size,families:v.families.size}]));
}
