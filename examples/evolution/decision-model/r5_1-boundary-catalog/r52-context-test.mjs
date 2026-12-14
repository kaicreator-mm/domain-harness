import assert from 'node:assert/strict';
import {loadEvidence,lookup52,gapReport} from './r52-lookup.mjs';
const d=loadEvidence();let checks=0;
for(const p of d.feedbackControl.comparisons){const q=lookup52(d,{scope:'P07',recipe:p.route,stratum:p.split});assert.deepEqual(q.contextualStrongDM0.comparisons,[p]);assert.equal(q.contextualStrongDM0.panels.length,1);assert.equal(q.formalD1_09,'COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY');checks++}
for(const p of d.relation.panels){const q=lookup52(d,{scope:'r5.dm1.relation-candidate/v1',recipe:p.route,stratum:p.split});assert.equal(q.node22Replay.semanticParity,400);assert.equal(q.targetRuntimeMatched,true);assert.equal(q.historicalSourceBuild.targetRuntimeMatched,false);checks++}
const g=gapReport(d);assert.equal(g.counts.exactModeRows,20);assert.equal(g.counts.feedbackContextualControlCalls,160);assert.equal(g.counts.relationNode22Calls,400);assert.equal(checks,10);
console.log(JSON.stringify({status:'PASS',sourcePins:Object.keys(d.sourcePins).length,queries:checks,scopedResearchClosure:true,D1_12:'COMPLETE_SCOPED_INDEPENDENT_RESEARCH_ACCEPTANCE'}));
