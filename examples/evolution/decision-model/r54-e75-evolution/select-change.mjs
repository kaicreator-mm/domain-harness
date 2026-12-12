// Research-only disposition; inputs are trusted controller findings, not raw model claims.
import assert from 'node:assert/strict';
export function selectChange(f){
 assert(f&&typeof f==='object'&&!Array.isArray(f));
 assert.deepEqual(Object.keys(f).sort(),['sourceVerified','referenceVerified','guardCorrect','factDefect','structuredResidual','semanticResidual','controlledGain','retentionPass','rootCompatible'].sort());
 for(const v of Object.values(f))assert([true,false,null].includes(v),'FINDING_TYPE');
 const result=(target,next,reason)=>({target,next,reason,authority:'NONE',adopt:false,train:false});
 if(f.sourceVerified!==true||f.referenceVerified!==true)return result('NONE','NEEDS_EVIDENCE','UNVERIFIED_SOURCE_OR_REFERENCE');
 if(f.rootCompatible!==true)return result('NONE','REVIEW_ROOT_COMPATIBILITY','ROOT_UNKNOWN_OR_CHANGED');
 if(f.guardCorrect!==true)return result('DM0','DIAGNOSE_GUARD','GUARD_NOT_ESTABLISHED');
 if(f.factDefect===true)return result('DM0','VERIFY_LOCAL_KNOWLEDGE_OR_RULE_REPAIR','KNOWN_FACT_DEFECT');
 if(f.factDefect!==false)return result('NONE','NEEDS_EVIDENCE','FACT_CAUSE_UNKNOWN');
 if(f.structuredResidual===true&&f.semanticResidual===true)return result('NONE','ISOLATE_CAUSES','MULTIPLE_RESIDUALS');
 if(f.structuredResidual!==true&&f.semanticResidual!==true)return result('NONE','NO_CHANGE_OR_NEEDS_EVIDENCE','NO_ESTABLISHED_RESIDUAL');
 const target=f.structuredResidual===true?'DM1':'DM2';
 if(f.controlledGain===false||f.retentionPass===false)return result(target,'KEEP_BASELINE','FAILED_GAIN_OR_RETENTION');
 if(f.controlledGain!==true||f.retentionPass!==true)return result(target,'DESIGN_CONTROLLED_INTERVENTION','CAUSAL_GAP_OPEN');
 return result(target,'SUBMIT_EXISTING_QUALIFICATION','SCOPED_GAIN_ONLY');
}
