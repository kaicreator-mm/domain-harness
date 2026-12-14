import assert from 'node:assert/strict';
import {nativeFacts} from '../r52-dm2-compact/research_routes.mjs';
// Domain code: explicit structured inputs only; no label, raw utterance or model fallback.
export function brief(task,host){
 assert(task.goal==='compare-procurement'&&['lowerSpend','largerReserve','unresolved'].includes(task.preference));
 assert(Number.isSafeInteger(task.minReserve)&&task.minReserve>=0);
 assert.equal(host.status,'OBSERVED');assert.equal(host.calls,2);assert.equal(host.effects,0);
 const facts=nativeFacts(host.post).facts;
 const alternatives=Object.entries(facts).map(([id,f])=>({
  id,status:f.status,eligible:f.status==='COMPLETE'&&f.remainingCents>=task.minReserve,
  reason:f.status!=='COMPLETE'?'QUOTE_REJECTED':f.remainingCents<task.minReserve?'RESERVE_TOO_LOW':'ELIGIBLE',
  ...(f.status==='COMPLETE'?{spend:f.totalCents,reserve:f.remainingCents}:{})
 }));
 const valid=alternatives.filter(x=>x.eligible);const ids=valid.map(x=>x.id);
 const best=(key,sign)=>valid.filter(x=>valid.every(y=>sign*x[key]<=sign*y[key])).map(x=>x.id);
 const spend=best('spend',1),reserve=best('reserve',-1);
 let choice=[],next;
 if(!valid.length)next='REVISE_CONSTRAINTS';
 else if(task.preference==='lowerSpend') {choice=spend;next=choice.length===1?'PREVIEW_RECOMMENDED':'ASK_TIE_BREAK';}
 else if(task.preference==='largerReserve'){choice=reserve;next=choice.length===1?'PREVIEW_RECOMMENDED':'ASK_TIE_BREAK';}
 else {choice=spend.filter(x=>reserve.includes(x));next=choice.length===1?'PREVIEW_RECOMMENDED':'ASK_PREFERENCE';}
 return {alternatives,eligibleIds:ids,lowestSpend:spend,largestReserve:reserve,recommendation:choice,next,links:host.links};
}
