import assert from 'node:assert/strict';
import {writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {planDomain} from './domain_plan.mjs';
import {loadEvidence} from '../r5_1-boundary-catalog/r52-lookup.mjs';
const e=loadEvidence(),base={scopeId:'test.domain/v1',profile:'tabular-outcome',inputModality:'STRUCTURED',dm0:'INADEQUATE',source:'AUTHORIZED',residualEvidence:true,nativeGuard:true};
const profiles=[['tabular-outcome',5],['tabular-cost',5],['set-choice',3],['temporal-risk',2],['graph-choice',1],['bounded-quantity',5],['evidence-choice',3],['feedback-update',1]];
const plans=profiles.map(([profile,count])=>{const p=planDomain({...base,profile},e);assert.equal(p.status,'BOUNDED_RESEARCH_PLAN');assert.equal(p.options.length,count);assert.equal(p.selectedCandidate,null);assert.equal(p.adoption,'NOT_AUTHORIZED');assert.equal(p.qualification,'NOT_QUALIFIED');assert(p.baseline&&p.boundary&&p.entry&&p.dataContract&&p.next.length===6);return p;});
const negatives=[{patch:{inputModality:'NATURAL_LANGUAGE'},status:'OUTSIDE_DM1'},{patch:{nativeGuard:false},status:'BLOCKED_NATIVE_GUARD'},{patch:{dm0:'ADEQUATE'},status:'DM0_ONLY'},{patch:{dm0:'UNMEASURED'},status:'BASELINE_FIRST'},{patch:{residualEvidence:false},status:'BASELINE_FIRST'},{patch:{source:'MISSING'},status:'BLOCKED_DATA_SOURCE'},{patch:{source:'UNAUTHORIZED'},status:'BLOCKED_DATA_SOURCE'}];
let checks=0;for(const [profile] of profiles)for(const n of negatives){const p=planDomain({...base,profile,...n.patch},e);assert.equal(p.status,n.status);assert.equal(p.options.length,0);assert.equal(p.selectedCandidate,null);assert.equal(p.adoption,'NOT_AUTHORIZED');checks++}
const invalid=[{profile:'unknown'},{dm0:'true'},{source:'assumed'},{scopeId:''},{nativeGuard:'yes'},{residualEvidence:1},{candidateDigest:'fake'},{inputModality:'MIXED'}];
for(const patch of invalid)assert.throws(()=>planDomain({...base,...patch},e));
const recipes=plans.flatMap(p=>p.options.filter(x=>x.recipe).map(x=>x.recipe));assert.equal(new Set(recipes).size,16);assert.equal(recipes.length,16);
const positive=plans.flatMap(p=>p.options.filter(x=>Array.isArray(x.evidence)&&x.recipe).flatMap(x=>x.evidence.flatMap(y=>y.panels.filter(z=>z.positiveUtility).map(z=>({recipe:x.recipe,families:y.families,stratum:z.stratum})))));
assert.deepEqual(positive,[{recipe:'temporal-risk-01',families:24,stratum:'shape'}]);assert.equal(plans.find(x=>x.profile==='feedback-update').options[0].evidence.originalLawRetention,'FRESH_EXACT_CONDITIONAL_LAW_STATISTICAL_RETENTION_NEGATIVE');assert.equal(plans.find(x=>x.profile==='feedback-update').options[0].evidence.prospectiveV2.status,'NOT_ESTIMABLE');
const output=JSON.stringify({schema:'r52-domain-plan-example/v1',plans},null,2)+'\n';writeFileSync(process.argv[2],output,{flag:'wx'});console.log(JSON.stringify({status:'PASS_DOMAIN_PLAN',node:process.version,profiles:8,registeredRecipes:16,options:25,stopChecks:checks,invalidRejected:invalid.length,positiveEvidence:positive,exampleSha256:createHash('sha256').update(output).digest('hex'),sourcePins:Object.keys(e.sourcePins).length,newFits:0,newWorkflows:0}));
