import assert from 'node:assert/strict';import {mkdtemp,rm} from 'node:fs/promises';import {tmpdir} from 'node:os';import {join} from 'node:path';
import {CandidateAssetElement} from '@kaicreator/dh-ext-asset';import {contentFingerprint} from '@kaicreator/dh-ext-data';import {EvolutionLifecycle} from './lifecycle.mjs';
const ok=value=>({status:'COMPLETE',value});const reject=code=>({status:'REJECT',reason:{code,message:code}});
const dir=await mkdtemp(join(tmpdir(),'dh-m02-technical-'));const rootContract='technical-counter/v1';const assets=new CandidateAssetElement(join(dir,'assets'),rootContract);let admitted=false,current=true,providerCalls=0,verificationCalls=0,consumerCalls=0;
const lifecycle=new EvolutionLifecycle({assetDirectory:join(dir,'assets'),feedbackDirectory:join(dir,'feedback'),rootContract,current:()=>current,admitScope:p=>admitted&&p.scopeRef==='technical-fixture-only'});
const unwrap=x=>{assert.equal(x.status,'COMPLETE',JSON.stringify(x));return x.value;};
try{
 const baseline=await assets.store({id:'technical-counter',revision:'base',rootContract,sourceRef:'synthetic-initial',content:{offset:0}});const initial={activeRef:baseline,baselineRef:baseline};
 const prepare=kind=>lifecycle.prepare({kind,scopeRef:'technical-fixture-only',revision:'fixture-1',input:{sample:2},read:input=>ok({actual:input.sample}),analyze:source=>ok({offset:1,actual:source.actual}),verify:op=>ok(op.actual===2&&op.offset===1)});
 const growth=unwrap(await prepare('growth')),repair=unwrap(await prepare('repair'));assert.equal(growth.evidence.rows.length,3);assert.equal(growth.evidence.lineage.length,2);assert.equal(repair.evidence.lineage.length,2);assert.notEqual(growth.evidence.runRef,repair.evidence.runRef);
 const provider=p=>{providerCalls++;return ok({id:'technical-counter',revision:'fixture-next',rootContract,sourceRef:p.sourceRef,content:{offset:p.opportunity.offset}});};
 const blocked=await lifecycle.stage(growth,provider);assert.equal(blocked.status,'UNKNOWN');assert.equal(providerCalls,0);
 admitted=true;const badLineage=await lifecycle.stage({...growth,scopeRef:'foreign'},provider);assert.equal(badLineage.status,'REJECT');assert.equal(providerCalls,0);
 const staged=unwrap(await lifecycle.stage(growth,provider));assert.equal(providerCalls,1);
 const verify=asset=>{verificationCalls++;return asset.content.offset===1?ok({validationRef:contentFingerprint(asset)}):reject('TECHNICAL_GUARD');};
 const denied=await lifecycle.select(growth,staged,initial,verify,()=>false);assert.equal(denied.status,'REJECT');assert.equal(initial.activeRef,baseline);
 const negative=await lifecycle.select(growth,staged,initial,()=>reject('TECHNICAL_BAD_CANDIDATE'),()=>true);assert.equal(negative.status,'REJECT');
 const selected=unwrap(await lifecycle.select(growth,staged,initial,verify,()=>true));assert.equal(selected.activeRef,staged.candidateRef);assert.equal(initial.activeRef,baseline);
 const execute=(asset,input)=>{consumerCalls++;return ok(input.sample+asset.content.offset);};const actualVerify=(asset,input,value)=>ok(value===input.sample+asset.content.offset);
 const next=await lifecycle.consume(selected,{sample:7},execute,actualVerify);assert.equal(next.outcome.status,'COMPLETE');assert.equal(next.outcome.value,8);
 const f1=unwrap(await lifecycle.recordFeedback(selected,next,'technical-isolated-rollback-exercise'));const f2=unwrap(await lifecycle.recordFeedback(selected,next,'technical-isolated-rollback-exercise'));assert.equal(f1,f2);
 assert.equal((await lifecycle.recordFeedback(initial,next,'wrong-selection')).status,'REJECT');
 const rolled=unwrap(await lifecycle.rollback(selected,f1,(asset,f)=>asset.content.offset===0&&f.content.observation.runRef===next.runRef?ok({validationRef:contentFingerprint(asset)}):reject('TECHNICAL_ROLLBACK_GUARD'),()=>true));assert.equal(rolled.activeRef,baseline);
 const old=await lifecycle.consume(rolled,{sample:9},execute,actualVerify);assert.equal(old.outcome.status,'COMPLETE');assert.equal(old.outcome.value,9);assert.notEqual(next.runRef,old.runRef);
 const repairedStaged=unwrap(await lifecycle.stage(repair,provider));const repaired=unwrap(await lifecycle.select(repair,repairedStaged,initial,verify,()=>true));assert.notEqual(repaired.activeRef,selected.activeRef);const repairedNext=await lifecycle.consume(repaired,{sample:11},execute,actualVerify);assert.equal(repairedNext.outcome.status,'COMPLETE');assert.equal(repairedNext.outcome.value,12);
 const midStale=await lifecycle.consume(rolled,{sample:10},execute,()=>{current=false;return ok(true);});assert.equal(midStale.outcome.status,'UNKNOWN');assert.equal(midStale.entered,true);
 current=false;const stale=await lifecycle.consume(rolled,{sample:10},execute,actualVerify);assert.equal(stale.outcome.status,'UNKNOWN');assert.equal(stale.entered,false);
 console.log(JSON.stringify({status:'ACTUAL_EXPOSED_TECHNICAL_LIFECYCLE_PASS_NOT_BUSINESS_WITNESS',growth:{run:growth.evidence.runRef,rows:growth.evidence.rows.length,lineage:growth.evidence.lineage.length},repair:{run:repair.evidence.runRef,rows:repair.evidence.rows.length,lineage:repair.evidence.lineage.length},blocked:blocked.status,badLineage:badLineage.status,denied:denied.status,negative:negative.status,providerCalls,verificationCalls,consumerCalls,baseline,selected,next,feedbackRef:f1,feedbackDedup:true,rolled,old,repaired,repairedNext,midStale:midStale.outcome.status,stale:stale.outcome.status,effects:0,oracle:'NOT_ADMITTED',businessCandidate:false,qualification:false}));
}finally{await rm(dir,{recursive:true,force:true});}
