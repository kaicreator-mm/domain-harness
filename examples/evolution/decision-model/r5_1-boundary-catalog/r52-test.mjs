import assert from 'node:assert/strict';
import {loadEvidence,lookup52,coverage52,gapReport} from './r52-lookup.mjs';
const d=loadEvidence();let original=0,resource=0,successor=0,relation=0,feedback=0,invalid=0;
for(const m of d.catalog.models)for(const stratum of ['original','shape','mechanism']){
 const q=lookup52(d,{scope:m.scope,recipe:m.recipe,families:m.families,stratum});
 assert.equal(q.models.length,1);assert.equal(q.models[0].training.asset.sha256,m.training.asset.sha256);assert.deepEqual(q.models[0].research,{[stratum]:m.research[stratum]});assert.equal(q.models[0].adoption,'NOT_AUTHORIZED');original++;
}
for(const m of d.supplement.resources)for(const sh of m.shapes){
 const q=lookup52(d,{scope:m.scope,recipe:m.recipe,families:m.families,shape:sh.shape});assert.deepEqual(q.models[0].resource.shapes,[sh]);resource++;
}
for(const p of d.successor.results){
 const q=lookup52(d,{scope:p.kind==='inventory-quantity'?'P02':'P06',recipe:p.route,stratum:p.stratum});assert.deepEqual(q.panels,[p]);assert.equal(q.originalFrozenResearch,'NOT_RUN');assert.equal(q.adoption,'NOT_AUTHORIZED');assert.equal(q.panels[0].positiveLossUtility,false);successor++;
}
for(const p of d.relation.panels){const q=lookup52(d,{scope:'r5.dm1.relation-candidate/v1',recipe:p.route,stratum:p.split});assert.deepEqual(q.panels,[p]);assert.equal(q.targetRuntimeMatched,true);assert.equal(q.historicalSourceBuild.targetRuntimeMatched,false);assert.equal(q.qualification,'NOT_QUALIFIED');relation++;}
for(const p of d.feedback.panels){const q=lookup52(d,{scope:'P07',recipe:p.route,stratum:p.split});assert.deepEqual(q.panels,[p]);assert.equal(q.formalD1_09,'COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY');assert.equal(q.historicalStage.formalD1_09,'NOT_COMPLETE');assert.equal(q.originalLawRetention,'FRESH_EXACT_CONDITIONAL_LAW_STATISTICAL_RETENTION_NEGATIVE');assert.equal(q.assets.length,1);feedback++;}
for(const q of [{scope:'P02',stratum:'original'},{scope:'P06',recipe:'fake'},{scope:'P02',families:48},{scope:'P06',shape:4},{scope:'P07',stratum:'original'},{scope:'P07',recipe:'formal'},{scope:'P07',families:48},{scope:'r5.dm1.relation-candidate/v1',stratum:'test'},{scope:'r5.dm1.relation-candidate/v1',shape:4},{scope:'workshop.schedule-goal',recipe:'linear-28'},{scope:'workshop.forecast-evidence-policy/v1',stratum:'production'},{scope:'all'}]){assert.throws(()=>lookup52(d,q));invalid++;}
const w=lookup52(d,{scope:'workshop.forecast-evidence-policy/v1'}),b=lookup52(d,{scope:'workshop.schedule-goal'}),g=lookup52(d,{scope:'generation'});
assert.equal(w.paired.costParity,52);assert.equal(w.adoption,'NOT_AUTHORIZED');assert.equal(b.businessWitness.witnessIds.length,5);assert(!Object.hasOwn(b,'compute'));assert.equal(g.generation.sealedBatchEvidence.verification.models,32);
const modes=coverage52(d);assert.equal(modes.length,20);assert.equal(modes.filter(x=>x.aggregateClosure).length,17);assert(modes.every(x=>x.dispositionResolved));assert.equal(modes.find(x=>x.id==='TM06').actualR52Evidence[0].status,'SCOPED_ACTUAL_UPDATE_AND_FRESH_EXACT_LAW_RETENTION_NEGATIVE_COMPLETE');
const gaps=gapReport(d);assert.equal(gaps.frontier.length,19);assert.equal(gaps.historicalFrontier.length,7);assert.equal(gaps.adoption,'NOT_AUTHORIZED');assert.equal(gaps.release,'NO');
assert.deepEqual([original,resource,successor,relation,feedback,invalid],[96,44,36,4,6,12]);
console.log(JSON.stringify({status:'PASS',node:process.version,sourcePins:Object.keys(d.sourcePins).length,originalResearchQueries:original,resourceQueries:resource,successorQueries:successor,relationQueries:relation,feedbackQueries:feedback,otherScopeQueries:3,negativeQueries:invalid,modeRows:modes.length,gapGroups:gaps.frontier.length,training:'NOT_RUN',adoption:'NOT_AUTHORIZED'}));
