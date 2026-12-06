import assert from 'node:assert/strict';
import {loadEvidence,lookup52,gapReport} from './r52-lookup.mjs';
const d=loadEvidence(),scope='r5.2.dm1.queue-allocation/v1';let panels=0,resources=0,reject=0;
for(const p of d.transferNode22.summary.filter(x=>x.scope===scope)){
 const q=lookup52(d,{scope,recipe:p.route,stratum:p.split});assert.deepEqual(q.panels,[p]);assert.equal(q.adoption,'NOT_AUTHORIZED');assert.equal(q.formalD1_11,'COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY');assert.equal(q.historicalStage.formalD1_11,'NOT_COMPLETE');panels++;
}
for(const r of d.transferResources.routes.filter(x=>x.scope===scope)){
 const q=lookup52(d,{scope,recipe:r.route,stratum:r.split});assert.deepEqual(q.resources,[r]);resources++;
}
const g=lookup52(d,{scope:'generation'});assert.equal(g.r52Transfer.generatedFits,3);assert.equal(g.r52Transfer.exactSemanticOverlap,1040);assert.equal(g.r52Transfer.oldLawRetention,'FRESH_EXACT_CONDITIONAL_LAW_COMMON_CONSUMER_NEGATIVE_UTILITY');assert.equal(g.r52Transfer.historicalStage.oldLawRetention,'NOT_ESTABLISHED');
for(const x of [{scope,stratum:'proxy'},{scope,recipe:'unknown'},{scope,families:48},{scope,shape:4},{scope:'generation',recipe:'queue48'}]){assert.throws(()=>lookup52(d,x));reject++}
assert.equal(panels,15);assert.equal(resources,4);assert.equal(reject,5);assert.equal(gapReport(d).counts.transferNode22Calls,1360);
console.log(JSON.stringify({status:'PASS',sourcePins:Object.keys(d.sourcePins).length,queuePanels:panels,resourceQueries:resources,generationQueries:1,invalidRejected:reject}));
