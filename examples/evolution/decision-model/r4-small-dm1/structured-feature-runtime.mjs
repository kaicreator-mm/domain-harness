import assert from 'node:assert/strict';
import {estimate} from './structured-forecast-baseline.mjs';
const okInt=(n,a,b)=>Number.isSafeInteger(n)&&n>=a&&n<=b;
function feat(s,c){
 const t=s.tasks.find(t=>t.id===c.taskId), h=t?estimate(s,t):null;
 const missing=s.tasks.filter(t=>t.duration===null), peers=missing.filter(q=>q.id!==t?.id);
 const spent=s.tasks.filter(q=>q.provenance==='HISTORICAL_ESTIMATE').reduce((n,q)=>n+(estimate(s,q)?.spread??12),0);
 const sum=(a)=>a.reduce((x,y)=>x+y,0);
 const history=t?s.history.filter(x=>x.workload===t.workload).map(x=>x.duration):[];
 const same=t?s.tasks.filter(q=>q.order===t.order&&q.id!==t.id):[];
 // Identifiers bind relationships only; never numeric or linguistic model features.
 return [1,...['read-duration','estimate-duration','stop-ask'].map(k=>+(c.kind===k)),s.remainingEvidence/2,missing.length/6,s.tolerance/12,s.readCost/12,s.estimateCost/12,spent/12,+(s.allowEstimates),s.failedReads.length/6,s.dueSlot/12,s.policy.horizon/12,+(!!t),+(!!t?.readAvailable),h?h.duration/12:0,h?h.spread/12:0,h?h.count/10:0,history.length?new Set(history).size/12:0,sum(same.map(q=>q.duration??0))/12,same.filter(q=>q.duration===null).length/6,t?(s.policy.closed[t.machine]??[]).length/12:0,peers.length/6,peers.filter(q=>q.readAvailable&&!s.failedReads.includes(q.id)).length/6,peers.filter(q=>!!estimate(s,q)&&spent+estimate(s,q).spread<=s.tolerance&&s.allowEstimates).length/6,peers.length?Math.min(...peers.map(q=>estimate(s,q)?.spread??12))/12:0,peers.length?Math.max(...peers.map(q=>estimate(s,q)?.spread??12))/12:0];
}
function validateState(s){
 assert.ok(typeof s.confirmedHypothetical==='boolean'&&typeof s.allowEstimates==='boolean');
 assert.ok(okInt(s.remainingEvidence,0,2)&&okInt(s.tolerance,0,12)&&okInt(s.readCost,0,12)&&okInt(s.estimateCost,0,12));
 assert.ok(okInt(s.policy.horizon,8,12)&&s.tasks.length===6&&new Set(s.tasks.map(t=>t.id)).size===6);
 assert.ok(s.tasks.every(t=>t.duration===null||okInt(t.duration,1,12)));
 assert.ok(s.tasks.every(t=>okInt(t.workload,1,100)&&typeof t.readAvailable==='boolean'));
 assert.ok(s.history.every(h=>okInt(h.workload,1,100)&&okInt(h.duration,1,12)));
 assert.ok(s.tasks.every(t=>t.after.every(a=>s.tasks.some(x=>x.id===a))));
 assert.ok(Array.isArray(s.failedReads)&&s.failedReads.every(id=>s.tasks.some(t=>t.id===id)));
 return s;
}

export {feat,validateState};
