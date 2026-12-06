import assert from 'node:assert/strict';
import {loadEvidence,lookup52,gapReport} from './r52-lookup.mjs';
const d=loadEvidence();for(const p of d.originalLawRetention.panels){const q=lookup52(d,{scope:'P07',recipe:p.route,stratum:'original-law-fresh'});assert.deepEqual(q.panels,[p]);assert.equal(q.statisticalCostRetentionAgainstBoth,false);assert.equal(q.adoption,'NOT_AUTHORIZED');assert.equal(q.formalD1_09,'COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY');assert.equal(q.historicalStage.formalD1_09,'NOT_COMPLETE');}
const all=lookup52(d,{scope:'P07',stratum:'original-law-fresh'});assert.equal(all.panels.length,4);assert.equal(all.comparisons.length,3);assert.equal(lookup52(d,{scope:'P07'}).freshOriginalLawRetention.actualCalls,320);
for(const p of [{recipe:'unknown'},{families:48},{shape:4}])assert.throws(()=>lookup52(d,{scope:'P07',stratum:'original-law-fresh',...p}));
assert.equal(gapReport(d).counts.feedbackOriginalLawRetentionCalls,320);
console.log(JSON.stringify({status:'PASS',sourcePins:Object.keys(d.sourcePins).length,newQueries:6,newRejected:3}));
