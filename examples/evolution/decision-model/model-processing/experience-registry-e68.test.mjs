import assert from 'node:assert/strict';
import {test} from 'node:test';
import {readFileSync} from 'node:fs';
import {validateRegistry,lookupExperience,migrationDiff} from './experience-registry.mjs';
import {loadExtendedRegistry} from './experience-registry-loader.mjs';
const read=p=>JSON.parse(readFileSync(new URL(p,import.meta.url)));
const base=read('./experience-registry.json'),ext=read('./experience-registry-e68.json'),contract=read('../../../../docs/product/DomainHarness_v0.11.10_TASK_DAG.json').r5_4DM2.experience;
const baseBytes=readFileSync(new URL('./experience-registry.json',import.meta.url));
const combined=loadExtendedRegistry(baseBytes,ext,contract),pins=r=>Object.fromEntries(r.dependenciesAndInvalidationRules.map(d=>[d.key,d.value]));
test('19 records, exact inherited prefix and distinct IDs',()=>{assert.equal(validateRegistry(combined,contract).length,19);assert.equal(base.entries.length,11);assert.deepEqual(combined.entries.slice(0,11),base.entries);assert.equal(new Set(combined.entries.map(x=>x.experienceId)).size,19)});
test('E61 negative and E62 positive both searchable',()=>{const r=lookupExperience(combined,ext.entries[0].lookup,contract);assert.deepEqual(r.matches.map(x=>x.disposition).sort(),['NEGATIVE','POSITIVE'])});
test('native transport acceptance retains Gemma fenced output limitation',()=>{const r=ext.entries.find(x=>x.modelAndRevision.id==='gemma-4-12b');assert.equal(r.actualOutcomeAndResourceCost.neutralJSONShape,false);assert.equal(r.confidenceAndScope.qualification,'NOT_QUALIFIED')});
test('fixture CPU results never native tech or SDK',()=>{for(const r of ext.entries.slice(4)){assert.equal(r.evidenceLevel,'FIXTURE_TEST');assert.equal(r.actualOutcomeAndResourceCost.actualSDKCalls,0);assert.equal(r.actualOutcomeAndResourceCost.newModelCalls,0);assert.equal(lookupExperience(combined,r.lookup,contract).matches.length,1)}});
test('changed implementation invalidates only affected entry',()=>{const targets=Object.fromEntries(combined.entries.map(r=>[r.experienceId,pins(r)]));targets['E65-SHARED'].implementationBlob='changed';const diff=migrationDiff(combined,targets,contract);assert.deepEqual(diff.filter(x=>x.decision==='REVALIDATE_AFFECTED').map(x=>x.experienceId),['E65-SHARED']);assert.equal(diff.filter(x=>x.decision==='EXACT_DEPENDENCIES_MATCH_REQUIRES_SCOPE_AUDIT').length,18)});
test('no record authorizes business',()=>{assert.ok(ext.entries.every(x=>x.confidenceAndScope.newBusinessAdmission===false&&x.confidenceAndScope.qualification==='NOT_QUALIFIED'))});

test('base byte drift fails even with equivalent JSON',()=>{assert.throws(()=>loadExtendedRegistry(Buffer.concat([baseBytes,Buffer.from(' ')]),ext,contract),/BASE_REGISTRY_PIN/)});
test('duplicate across extension and base rejects',()=>{const e=structuredClone(ext);e.entries[0].experienceId=base.entries[0].experienceId;assert.throws(()=>loadExtendedRegistry(baseBytes,e,contract),/ID/)});
test('E61 failure and recovery have separate source pins',()=>{const e=ext.entries.find(x=>x.experienceId==='E61-CPM2-BOS-NEG');assert.notEqual(e.implementationRef[0].commit,e.reusableAlgorithmOrRecipe[0].commit);assert.equal(e.implementationRef[0].digest,pins(e).implementationBlob);assert.equal(e.reusableAlgorithmOrRecipe[0].digest,pins(e).recoveryImplementationBlob)});
