import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';

const policy=Object.freeze({
 COMPLETE:{handoff:'REPORT_ONLY',category:'RESULT_AVAILABLE'},
 OBSERVED:{handoff:'REPORT_ONLY',category:'RESULT_AVAILABLE'},
 UNKNOWN:{handoff:'REQUEST_MISSING_FACT',category:'FACT_UNAVAILABLE'},
 REJECT:{handoff:'REVIEW_REJECTION',category:'RULE_REJECTION'},
 ASK:{handoff:'REQUEST_REQUIRED_INPUT',category:'INPUT_REQUIRED'},
 WAIT:{handoff:'WAIT_FOR_EVIDENCE',category:'EVIDENCE_PENDING'},
 FAILED:{handoff:'REVIEW_EXECUTION_FAILURE',category:'EXECUTION_FAILED'}
});

export function diagnoseNative(status,reasonCode){
 if(!Object.hasOwn(policy,status)) return {status,reasonCode:reasonCode??null,category:'UNSUPPORTED_NATIVE_STATUS',handoff:'STOP_UNSUPPORTED_STATUS',authority:'NONE',ready:false};
 const p=policy[status];
 if(status!=='COMPLETE'&&status!=='OBSERVED'&&(typeof reasonCode!=='string'||!reasonCode.trim())) return {status,reasonCode:null,category:'MISSING_NATIVE_REASON',handoff:'STOP_MISSING_REASON',authority:'NONE',ready:false};
 const clarify=status==='ASK'&&reasonCode==='CLARIFY_CRITERION';
 return {status,reasonCode:reasonCode??null,category:clarify?'CRITERION_UNRESOLVED':p.category,handoff:clarify?'CLARIFY_CRITERION':p.handoff,authority:'NONE',ready:true};
}
export function composeDiagnosticReport(row,modelDraft=null,knownDefect=null){
 if(!row?.id||!row.domain||!row.sourceBlob||typeof row.facts!=='object'||row.facts===null||Array.isArray(row.facts)) throw Error('Invalid source record');
 const diagnosis=diagnoseNative(row.status,row.reasonCode??row.facts.code??null);
 const facts=structuredClone(row.facts);
 let draftStatus='NOT_PROVIDED';
 if(modelDraft!==null){
   if(modelDraft.id!==row.id||modelDraft.domain!==row.domain) draftStatus='IDENTITY_MISMATCH';
   else if(typeof modelDraft.summary!=='string'||!modelDraft.summary.trim()) draftStatus='INVALID_DRAFT';
   else if(modelDraft.summary.includes('\uFFFD')) draftStatus='TRANSPORT_DAMAGED';
   else if((modelDraft.native_status??modelDraft.status)!==row.status) draftStatus='STATUS_MISMATCH';
   else if(knownDefect) draftStatus='OBSERVED_DEVELOPMENT_DEFECT';
   else draftStatus='DRAFT_ONLY_SEMANTIC_UNVERIFIED';
 }
 // Native report is authoritative; free text from legacy model output is never executable or published.
 return {id:row.id,domain:row.domain,sourceBlob:row.sourceBlob,facts,diagnosis,publication:'NATIVE_REPORT_ONLY',authority:'NONE',modelDraft:{disposition:draftStatus,knownDefect:knownDefect??null,usedForBusinessOutput:false},effects:0};
}
function increment(obj,key){obj[key]=(obj[key]??0)+1;}
export function runCorpus(input){
 const counts={},handoffs={},categories={},perDomain={},reasonCounts={},hash=createHash('sha256');let rows=0,notReady=0,authorityViolations=0;
 for(const src of input.sources){
   if(!src.blob||!Array.isArray(src.keys)||!Array.isArray(src.rows)||Object.hasOwn(perDomain,src.domain)) throw Error('Invalid projection source');
   const d={rows:0,statuses:{},handoffs:{},reasonCounts:{}};
   for(let ordinal=0;ordinal<src.rows.length;ordinal++){
     const k=src.keys[src.rows[ordinal]];
     if(!Array.isArray(k)||k.length!==2) throw Error('Bad pair index');
     const [status,code]=k;
     const r=diagnoseNative(status,code);
     rows++;d.rows++;increment(counts,status);increment(d.statuses,status);increment(handoffs,r.handoff);increment(d.handoffs,r.handoff);increment(categories,r.category);
     if(code!==null){increment(reasonCounts,code);increment(d.reasonCounts,code);}
     if(!r.ready)notReady++;if(r.authority!=='NONE')authorityViolations++;
     hash.update(JSON.stringify([src.domain,src.blob,ordinal,r])+'\n');
   }
   perDomain[src.domain]=d;
 }
 const draftDispositions={},consumption=[];const seen=new Set();
 for(const item of input.pilot){
   if(seen.has(item.row.id))throw Error('Duplicate pilot ID');seen.add(item.row.id);
   const r=composeDiagnosticReport(item.row,item.modelDraft,item.knownDefect);
   if(JSON.stringify(r.facts)!==JSON.stringify(item.row.facts)||r.authority!=='NONE'||r.diagnosis.status!==item.row.status||r.modelDraft.usedForBusinessOutput||r.effects!==0)throw Error('Consumer invariants failed '+item.row.id);
   increment(draftDispositions,r.modelDraft.disposition);consumption.push(r);
 }
 return {rows,statuses:counts,handoffs,categories,reasonCounts,distinctReasonCodes:Object.keys(reasonCounts).length,perDomain,notReady,authorityViolations,diagnosisSHA256:hash.digest('hex'),pilot:{rows:consumption.length,draftDispositions,modelTextPublished:0,exactFacts:consumption.length,zeroEffects:consumption.length,results:consumption,sha256:createHash('sha256').update(JSON.stringify(consumption)).digest('hex')}};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const p=JSON.parse(readFileSync(process.argv[2]??0,'utf8'));
 console.log(JSON.stringify(runCorpus(p)).replace(/[^\x00-\x7f]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0')));
}
