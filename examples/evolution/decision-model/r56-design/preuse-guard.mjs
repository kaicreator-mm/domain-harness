// Additional non-dispatching preflight. Preserve exact reviewed closure-policy bytes.
// The only accepted schedule here is the immutable activated default. A future
// override requires a new authenticated controller receipt and explicit implementation.
import {createHash} from 'node:crypto';
import {domains,dimensions,planStage,rotateFocus} from './closure-policy.mjs';
const pinnedDag='4c7fd0b9ff85d3c67fc6b9879b51e76aa1ef3b1f';
const no=reason=>({status:'HOLD',reason,dispatch:false,qualification:false});
const gitBlob=b=>createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex');
const sameOrder=x=>Array.isArray(x)&&x.length===domains.length&&domains.every((d,i)=>Object.hasOwn(x,i)&&x[i]===d);
const sourceAllowed=new Set(['cpuMillis','peakRssMiB','failedAttempts']);
const localPrepAllowed=new Set([...sourceAllowed,'d0Calls','nativeCalls','guardCalls','toolCalls']);
function schedule(s,bytes){
 if(!s||!Buffer.isBuffer(bytes)||gitBlob(bytes)!==pinnedDag)return false;
 let j;try{j=JSON.parse(bytes)}catch{return false}
 return j.status==='ACTIVE_R5_6'&&j.r5_6DM2?.status==='ACTIVE_OWNER_CONFIRMED_SCOPED_R5_6'&&j.r5_6DM2?.dispatch===false&&sameOrder(j.r5_6DM2?.policy?.schedule?.domainOrder)&&sameOrder(s.domainOrder)&&s.scheduleBlob===pinnedDag&&s.authorizedOverride===false;
}
function mode(s){
 if(s.prepContractBound!==true||s.prepMode!==s.boundPrepMode)return false;
 let allowed;
 if(s.prepMode==='SOURCE_ONLY'&&s.prepOperation==='READ_ONLY_SOURCE_LINEAGE'&&s.dataMutation===false)allowed=sourceAllowed;
 else if(s.prepMode==='AUTHORIZED_TRAIN_CAL_DEV_PREPARATION'&&s.prepOperation==='LOCAL_DATA_PREPARATION'&&s.dataMutation===true&&s.dataPreparationAuthorized===true&&s.trainCalDevOnly===true)allowed=localPrepAllowed;
 else return false;
 if(s.externalGeneration!==false||s.modelEvaluation!==false||s.modelInference!==false||s.fit!==false||s.independentAccess!==false)return false;
 if(!s.ledger||Object.keys(s.ledger).length!==dimensions.length)return false;
 return dimensions.every(k=>s.ledger[k]&&Number.isSafeInteger(s.ledger[k].requested)&&s.ledger[k].requested>=0&&(allowed.has(k)||s.ledger[k].requested===0));
}
export function guardedStage(s,canonicalBytes){
 if(!schedule(s,canonicalBytes))return no('UNVERIFIED_SCHEDULE_OR_OVERRIDE');
 if(s.operation==='PREP'&&!mode(s))return no('PREP_MODE_RESOURCE_MISMATCH');
 // These inputs still require controller authentication. Do not clear canonical
 // operational HOLD on the basis of this candidate result.
 return planStage(s);
}
export function guardedRotation(s,canonicalBytes){
 if(!schedule(s,canonicalBytes))return no('UNVERIFIED_SCHEDULE_OR_OVERRIDE');
 if(s.domain!==domains[domains.indexOf(s.focus)+1])return no('ROTATION_NOT_FROZEN_SUCCESSOR');
 return rotateFocus(s);
}
