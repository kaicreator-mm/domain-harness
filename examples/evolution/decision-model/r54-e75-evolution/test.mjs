import assert from 'node:assert/strict';
import fs from 'node:fs';
import {selectChange} from './select-change.mjs';
const read=p=>JSON.parse(fs.readFileSync(new URL(p,import.meta.url)));
const price=read('../../../qualification/evolution/evidence/defective-isolation.json'),d1=read('../r5_2-p07-feedback/summary.json'),d2=read('../r54-e74-matched-cost/receipt.json');
const v=price.defectiveIsolation;
assert.equal(v.oldAsset.content.unitCents,800);assert.equal(v.reference.unitCents,1200);
assert(v.isolatedRuns.every(r=>r.terminal.value.totalCents===r.input.quantity*800&&r.guard.status==='COMPLETE'));
assert.equal(v.deniedOld.status,'REJECT');assert.equal(v.activeRefUnchanged,v.newRef);assert.equal(price.effects,0);
assert.equal(d1.actualCollection,240);assert.equal(d1.actualPostUpdate,480);assert(d1.comparisons.filter(x=>x.split==='shift').every(x=>x.positiveUtility===false));
assert.equal(d1.originalLawRetention,'NOT_ESTABLISHED');
assert.equal(d2.actual.stats.D1.fullPass,0);assert.equal(d2.actual.stats.D2.fullPass,1);
assert.equal(d2.actual.stats.D1.adviceLengthStops+d2.actual.stats.D2.adviceLengthStops,8);
const base={sourceVerified:true,referenceVerified:true,guardCorrect:true,factDefect:false,structuredResidual:false,semanticResidual:false,controlledGain:null,retentionPass:null,rootCompatible:true};
const scenarios=[
 ['PRICE', {...base,factDefect:true},'DM0','VERIFY_LOCAL_KNOWLEDGE_OR_RULE_REPAIR'],
 ['DM1_NEGATIVE',{...base,structuredResidual:true,controlledGain:false},'DM1','KEEP_BASELINE'],
 ['DM2_HISTORICAL',{...base,referenceVerified:null,semanticResidual:true},'NONE','NEEDS_EVIDENCE'],
 ['DM2_RESEARCH_HYPOTHESIS',{...base,semanticResidual:true},'DM2','DESIGN_CONTROLLED_INTERVENTION'],
 ['UNKNOWN_SOURCE',{...base,sourceVerified:null,factDefect:true},'NONE','NEEDS_EVIDENCE'],
 ['ROOT_CHANGE',{...base,rootCompatible:false,factDefect:true},'NONE','REVIEW_ROOT_COMPATIBILITY'],
 ['GUARD_FAILURE',{...base,guardCorrect:false,semanticResidual:true},'DM0','DIAGNOSE_GUARD'],
 ['MULTIPLE',{...base,structuredResidual:true,semanticResidual:true},'NONE','ISOLATE_CAUSES'],
 ['RETENTION_FAIL',{...base,structuredResidual:true,controlledGain:true,retentionPass:false},'DM1','KEEP_BASELINE'],
 ['GAIN_NOT_AUTHORITY',{...base,semanticResidual:true,controlledGain:true,retentionPass:true},'DM2','SUBMIT_EXISTING_QUALIFICATION'],
 ['NO_DEFECT',base,'NONE','NO_CHANGE_OR_NEEDS_EVIDENCE'],
 ['UNKNOWN_FACT',{...base,factDefect:null,semanticResidual:true},'NONE','NEEDS_EVIDENCE']
];
const results=scenarios.map(([id,f,target,next])=>{const r=selectChange(f);assert.equal(r.target,target,id);assert.equal(r.next,next,id);assert.equal(r.authority,'NONE');assert.equal(r.adopt,false);assert.equal(r.train,false);return {id,findings:f,result:r}});
assert.throws(()=>selectChange({...base,controlledGain:'true'}),/FINDING_TYPE/);
console.log('RESULT '+JSON.stringify({status:'PASS_SCOPED_RESEARCH_DISPOSITION',sourceDerived:3,policyCases:9,invalidSchema:1,results,newSDKCalls:0,newModelCalls:0,gpuAttempts:0,heldout:'NOT_READ',qualification:'NOT_QUALIFIED'}));
