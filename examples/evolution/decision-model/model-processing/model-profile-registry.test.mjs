import assert from "node:assert/strict";
import {readFileSync,writeFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {createRegistry,profileMigration,validateProfiles} from "./model-profile-registry.mjs";
import {historicalAdapters} from "./historical-receipt-adapters.mjs";
import {validateRegistry,migrationDiff} from "./experience-registry.mjs";
const [receiptDir,out]=process.argv.slice(2);
const load=n=>JSON.parse(readFileSync(new URL(n,import.meta.url)));
const data=load("./model-profiles.json"),experience=load("./experience-registry.json"),contract=load("../../../../docs/product/DomainHarness_v0.11.10_TASK_DAG.json").r5_4DM2.experience;
const readRef=ref=>{const b=readFileSync(receiptDir+"/"+ref.blob);assert.equal(createHash("sha1").update("blob "+b.length+"\0").update(b).digest("hex"),ref.blob);return b};
const receipts=Object.fromEntries(Object.entries(data.refs).map(([k,v])=>[k,JSON.parse(readRef(v))]));
const rows=validateRegistry(experience,contract),checks=[];
for(const e of rows)for(const ref of [...e.testAndEvidenceRefs,...e.implementationRef])readRef({...ref,blob:ref.digest});
const profileById=new Map(data.profiles.map(p=>[p.id,p]));
for(const p of data.profiles){const m=receipts.portfolio.models.find(x=>x.id===p.id);assert.equal(p.identity.modelSHA256,m.gguf.sha256);assert.equal(p.identity.revision,m.gguf.rev);assert.equal(p.identity.architecture,m.architecture);assert.equal(p.identity.bytes,m.gguf.bytes)}
for(const e of rows){
 const p=profileById.get(e.modelAndRevision.id),pins=Object.fromEntries(e.dependenciesAndInvalidationRules.map(d=>[d.key,d.value]));
 for(const k of ["modelSHA256","revision","architecture","quantization","runtimeCommit","serverSHA256","linkageReceiptSHA256"])assert.equal(pins[k],p.identity[k],e.experienceId+":"+k);
 assert.equal(e.modelAndRevision.ggufRevision,p.identity.revision);
 assert.equal(e.confidenceAndScope.qualification,"NOT_QUALIFIED");
}
const near=(a,b)=>assert(Math.abs(a-b)<=Math.max(1e-10,Math.abs(b)*1e-8),a+" vs "+b);
const metric=id=>rows.find(e=>e.experienceId===id).actualOutcomeAndResourceCost;
const cm=receipts["experience:d6612a4e038cd381ec685e5615c7dbbf636086ab"].actual,cn=receipts["experience:9fd11815c080b17e704ba9f253b0ec189843a7db"],cd=receipts["experience:059742eb20324dbe9a9a5cae27dd02d5dd1e7bdb"].actual;
const gn=receipts["experience:bcc2c66411505aeead4a3b0b5171ea57ad86ad04"],gp=receipts["experience:af215a40df94015cf1df83b05ce7bbe47e498954"],mh=receipts.moeFit.execution.receipt,mq=receipts["experience:836547628c6217bc83de147f11ba1f695990d506"],vc=receipts.moeCompiler.actual;
function compare(id,want){const actual=metric(id);assert.deepEqual(Object.keys(actual).sort(),Object.keys(want).sort());for(const [k,v] of Object.entries(want)){if(typeof v==="number")near(actual[k],v);else if(Array.isArray(v)&&v.every(x=>typeof x==="number")){assert.equal(actual[k].length,v.length);actual[k].forEach((n,i)=>near(n,v[i]))}else assert.deepEqual(actual[k],v)}checks.push("source metrics:"+id)}
compare("CPM2-HEAD-001",{updates:cm.fit.updates,trainCE:[cm.fit.initialCE,cm.fit.finalCE],nativeMaxAbs:cm.nativeParity.predictedReloadMaxAbs,peakMiB:cm.peakMiB,gpuSeconds:cm.gpuWallSeconds});
compare("CPM2-DOWN-NEG-001",{updates:cn.actual.fit.updates,relativeDeltaError:cn.readback.parity.relativeDeltaError,cosine:cn.readback.parity.deltaCosine,peakMiB:cn.actual.peakMiB,gpuSeconds:cn.actual.gpuLeaseSeconds});
compare("CPM2-DOWN-001",{updates:cd.fit.updates,relativeDeltaError:cd.nativeParity.relativeDeltaError,cosine:cd.nativeParity.deltaCosine,peakMiB:cd.peakMiB,gpuSeconds:cd.gpuLeaseSeconds});
compare("G12-DOWN-NEG-001",{updates:gn.updates,predictedDeltaRMS:gn.predictedDeltaRMS,trainCE:gn.trainCE,gpuReload:gn.native,cpuSeconds:gn.wallSeconds});
compare("G12-DOWN-001",{updates:receipts["experience:401df8d62cdca21d80f5eb0d68bf7962f268dcf3"].updates,relativeDeltaError:gp.metrics.relativeRMS,cosine:gp.metrics.cosine,trainCE:gp.metrics.trainCE,peakMiB:gp.peakMiB,gpuSeconds:gp.gpuWallSeconds});
compare("CPM15-HEAD-001",{updates:mh.fit.updates,trainCE:[mh.fit.initialCE,mh.fit.finalCE],nativeMaxAbs:mh.reload.maxAbsPredictedVsReloaded,peakMiB:mh.peakMiB,gpuSeconds:mh.wallSeconds,zeroExact:receipts.moeE59.actual.zero.zeroExact,zeroRows:receipts.moeE59.actual.zero.rows,zeroLeaseSeconds:receipts.moeE59.actual.gpuWallSeconds,zeroPeakMiB:receipts.moeE59.actual.peakMiB});
function ratio(xs){return xs.filter(x=>x.pass).length+"/"+xs.length}
compare("CPM15-Q8-NEG-001",{absolutePass:ratio(mq.prepare.parity.fp32),deltaPass:ratio(mq.delta.rows.filter(x=>x.mode==="fp32")),optimizerUpdates:mq.trainingUpdates});
compare("CPM15-Q8-001",{absolutePass:ratio(mq.prepare.parity.q8_ste),deltaPass:ratio(mq.delta.rows.filter(x=>x.mode==="q8_ste")),repeat:mq.delta.repeatPass?mq.delta.repeat.length+"/"+mq.delta.repeat.length+" exact":"FAIL",optimizerUpdates:mq.trainingUpdates,peakMiB:mq.execution.basePeakMiB});
compare("CPM15-VOCAB-001",{rows:vc.rows,targets:vc.targets,trainTargets:vc.trainTargets,calTargets:vc.calTargets,fixtureChecks:vc.fixtureChecks,eogIds:vc.eogIds,readbackFiles:receipts.moeCompiler.readback.files,gpu:vc.gpu,httpRows:receipts.moeE59.actual.server.rows,httpParity:receipts.moeE59.actual.server.byteAndTokenParity});
const m172=receipts.moeM172,m179=receipts.moeBranch,m180=receipts.moeM180;
compare("CPM15-SUBSPACE-NEG-001",{trainCE:[m172.fit.receipt.fit.baseTrainCE,m172.fit.receipt.fit.trainCE],joint:[m172.metrics.base.jointCorrect,m172.metrics.m172.jointCorrect],devRows:m172.metrics.base.domainRows,acceptedSteps:m172.fit.receipt.fit.rounds.filter(x=>x.accepted).length});
compare("CPM15-INTERNAL-001",{internalSteps:m179.fit.acceptedSteps.internal,allAccepted:m179.fit.counts.accepted,preflightRejected:m179.fit.counts.preflightRejected,zeroExact:m179.fit.finals.find(x=>x.kind==="internal").zero.pass,joint:[m179.eval.structured.routes.base.joint,m179.eval.structured.routes.internal.joint],retention:m179.eval.structured.routes.internal.retention,devRows:m179.eval.structured.domainCount,replayMaxLogitError:m180.actual.reproduction.routes.internal.maxLogitError,replayMaxBranchScoreError:m180.actual.reproduction.routes.internal.maxBranchScoreError});
const registry=createRegistry(data,historicalAdapters),real=data.profiles.map(p=>registry.regress(p.id,receipts));
assert(real.every(x=>x.status==="PASS_HISTORICAL_RECEIPT_REGRESSION"&&x.checks.length===5));
for(const p of data.profiles)for(const stage of Object.keys(p.capabilities)){const z=registry.plan(p.id,stage);assert.equal(z.authority,"NONE");assert.deepEqual(z.capability,p.capabilities[stage])}
function test(name,fn){fn();checks.push(name)}
test("unknown model/stage/backend fail closed",()=>{
 assert.equal(registry.plan("unknown","runtime").status,"BLOCKED_UNKNOWN_MODEL");
 assert.equal(registry.plan(data.profiles[0].id,"unknown").status,"BLOCKED_UNKNOWN_STAGE");
 const x=structuredClone(data);x.profiles[0].backend="unknown";assert.equal(createRegistry(x,historicalAdapters).regress(x.profiles[0].id,receipts).status,"BLOCKED_UNKNOWN_OR_MISMATCHED_BACKEND");
});
const fixture=structuredClone(data.profiles[0]);fixture.id="fixture-fourth";fixture.kind="SYNTHETIC_FIXTURE";fixture.backend="fixture-fourth/v1";fixture.identity.architecture="fourth-architecture";fixture.identity.ggufArchitecture="fourth-gguf";fixture.identity.modelSHA256="a".repeat(64);fixture.identity.revision="b".repeat(40);
for(const k of Object.keys(fixture.capabilities))fixture.capabilities[k]={state:"FIXTURE_ONLY",refs:[]};
let fixtureCalls=0;
const mock={id:fixture.backend,architecture:fixture.identity.architecture,kind:"SYNTHETIC_FIXTURE",regress:p=>{fixtureCalls++;return {id:p.id,status:"FIXTURE_ONLY",qualification:"NOT_QUALIFIED",dispatch:false}}};
const added=structuredClone(data);added.profiles.push(fixture);
const ar=createRegistry(added,[...historicalAdapters,mock]),addition=profileMigration(data,added);
test("fourth backend addition and all three old adapters",()=>{
 assert.equal(ar.regress(fixture.id,{}).status,"FIXTURE_ONLY");assert.equal(fixtureCalls,1);
 assert.deepEqual(data.profiles.map(p=>ar.regress(p.id,receipts)),real);
 assert.equal(addition.filter(x=>x.status==="ADDED").length,1);assert(addition.filter(x=>x.id!==fixture.id).every(x=>x.affected.length===0));
});
test("fixture promotion rejected",()=>{const x=structuredClone(added);x.profiles.at(-1).capabilities.runtime={state:"SCOPED_ACTUAL",refs:["cpm2Runtime"]};assert.throws(()=>validateProfiles(x),/FIXTURE_PROMOTION/)});
test("backend architecture mismatch rejected",()=>{const x=structuredClone(added);x.profiles.at(-1).identity.architecture="wrong";assert.equal(createRegistry(x,[...historicalAdapters,mock]).plan(fixture.id,"runtime").status,"BLOCKED_UNKNOWN_OR_MISMATCHED_BACKEND")});
const replacement=structuredClone(data);replacement.profiles[0].identity.modelSHA256="c".repeat(64);replacement.profiles[0].identity.revision="d".repeat(40);
const rep=profileMigration(data,replacement);
test("one model replacement invalidates only that model",()=>{
 assert.equal(rep[0].affected.length,7);assert(rep.slice(1).every(x=>x.affected.length===0));
 assert.throws(()=>createRegistry(replacement,historicalAdapters).regress(replacement.profiles[0].id,receipts),/RUNTIME_PIN/);
 assert.deepEqual(replacement.profiles.slice(1).map(p=>createRegistry(replacement,historicalAdapters).regress(p.id,receipts)),real.slice(1));
});
const runtimeChange=structuredClone(data);runtimeChange.profiles[1].identity.runtimeCommit="e".repeat(40);
const rd=profileMigration(data,runtimeChange);
test("runtime change isolates downstream stages",()=>{assert.deepEqual(rd[1].affected,["runtime","compiler","fit","reload","evaluation"]);assert(rd[0].affected.length===0&&rd[2].affected.length===0)});
const sourceChange=structuredClone(data);sourceChange.refs.moeCompiler.blob="a".repeat(40);
test("compiler evidence change propagates",()=>{const x=profileMigration(data,sourceChange);assert.deepEqual(x[2].affected,["compiler","fit","reload","evaluation"]);assert(x.slice(0,2).every(y=>y.affected.length===0))});
const shared=structuredClone(data);shared.refs.architecture.blob="a".repeat(40);
test("shared architecture source change invalidates dependent stages",()=>{assert(profileMigration(data,shared).every(x=>x.affected.includes("inventory")&&!x.affected.includes("acquisition")))});
const targets=Object.fromEntries(rows.map(e=>[e.experienceId,Object.fromEntries(e.dependenciesAndInvalidationRules.map(d=>[d.key,d.value]))]));
for(const e of rows.filter(e=>e.modelAndRevision.id===replacement.profiles[0].id)){targets[e.experienceId].modelSHA256=replacement.profiles[0].identity.modelSHA256;targets[e.experienceId].revision=replacement.profiles[0].identity.revision}
const ed=migrationDiff(experience,targets,contract);
test("experience invalidation matches model replacement",()=>{assert.equal(ed.filter(x=>x.decision==="REVALIDATE_AFFECTED").length,3);assert(ed.filter(x=>x.decision==="REVALIDATE_AFFECTED").every(x=>x.experienceId.startsWith("CPM2-")));assert.equal(ed.filter(x=>x.decision==="EXACT_DEPENDENCIES_MATCH_REQUIRES_SCOPE_AUDIT").length,8)});
test("MoE/2B identical neutral token artifact but distinct base",()=>{assert.equal(receipts.cpm2Compiler.repair.actual.files["native-tokens.json"],vc.files["native-tokens.json"]);assert.notEqual(data.profiles[0].identity.modelSHA256,data.profiles[2].identity.modelSHA256)});
test("E59 corrupted zero capture rejected",()=>{const x=structuredClone(receipts);x.moeE59.actual.zero.zeroSHA256="f".repeat(64);assert.throws(()=>registry.regress(data.profiles[2].id,x),/E59_NATIVE_PARITY/)});
test("M172 negative cannot be promoted",()=>{const x=structuredClone(receipts);x.moeM172.metrics.m172.jointCorrect++;assert.throws(()=>registry.regress(data.profiles[2].id,x),/M172_NEGATIVE/)});
test("M180 internal replay must pass",()=>{const x=structuredClone(receipts);x.moeM180.actual.reproduction.routes.internal.parityPass=false;assert.throws(()=>registry.regress(data.profiles[2].id,x),/M180_REPRODUCTION/)});
const result={status:"PASS_SCOPED_PROFILE_AND_MIGRATION_REHEARSAL",realHistoricalAdapters:real,checks,addition,replacement:rep,runtimeChange:rd,experienceMigration:ed,actualModelsExecuted:0,gpu:"NOT_RUN",fit:"NOT_RUN",qualification:"NOT_QUALIFIED",heldout:"NOT_READ"};
writeFileSync(out,JSON.stringify(result,null,2)+"\n");console.log(JSON.stringify(result));
