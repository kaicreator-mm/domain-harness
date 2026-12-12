import assert from 'node:assert/strict';
import {digest} from './pipeline.mjs';
import {renderReport} from '../r55-air/d0-report.mjs';
import {renderDocument,verifyDocument} from '../r55-compliance/d0-document.mjs';

// Append-only technical sidecars. Pair with the original renderer and receipt; not a replacement.
// Source provenance is scoped to the historical fixture, not caller authentication.
const base=a=>({caseId:a.caseId,status:a.status,language:a.language,authority:'NONE',publication:'DRAFT_ONLY',evidence:structuredClone(a.evidence)});
export function extendAir(row,native,receipt){
 const a=renderReport(row,native,receipt),r=row.task.request,en=a.language==='en';
 let band=null,submittedObservation=null,text=a.text;
 if(a.status==='COMPLETE'){
  const {index,rule,category}=a.facts;
  band={index,category,min:rule.min,max:rule.max,lowerInclusive:true,upperInclusive:true};
  text+=(en?' Inclusive classification interval: ':' 分类闭区间：')+rule.min+'–'+rule.max+'.';
 }else if(a.reasonCode==='AQI_FACT_UNRESOLVED'){
  const o=r.observation;
  assert(o&&typeof o==='object'&&!Array.isArray(o),'OBSERVATION_REQUIRED');
  submittedObservation={source:typeof o.source==='string'?o.source:null,day:Number.isSafeInteger(o.day)?o.day:null,index:Number.isSafeInteger(o.index)?o.index:null,verification:'UNRESOLVED',category:null};
  // Submitted fields are explicitly not independently verified observations.
  text+=(en?' Submitted observation source (unverified): ':' 提交的观测来源（未核验）：')+JSON.stringify(submittedObservation.source)+(en?'; no classification.':'；不进行分类。');
 }
 return {...base(a),extension:{band,submittedObservation},text};
}
export function extendCompliance(row,native,receipt,world){
 assert.deepEqual(verifyDocument(row,world),native,'HOST_REPLAY_MISMATCH');
 const a=renderDocument(row,native,receipt,digest(world)),en=a.language==='en';
 let requirements=null,text=a.text;
 if(a.status==='COMPLETE'){
  const f=a.facts,required=world.tables.document_rules[0][0];
  assert(typeof required==='string'&&required.length>0);
  assert(f.missingAttachments.every(x=>x===required));
  const missing=f.missingAttachments.includes(required),pending=f.recordedApproval==='PENDING';
  const nextActions=[...(missing?['PROVIDE_REQUIRED_ATTACHMENT']:[]),...(pending?['OBTAIN_RECORDED_APPROVAL']:[])];
  if(!nextActions.length)nextActions.push('SUBMIT_FOR_REVIEW');
  requirements={requiredAttachment:required,attachmentPresent:!missing,recordedApproval:f.recordedApproval,nextActions,readyForReview:f.readyForReview,certification:'NONE'};
  assert.equal(f.readyForReview,!missing&&!pending);
  text+=(en?' Required attachment: ':' 所需附件：')+required+(missing?(en?' (missing).':'（缺失）。'):(en?' (present).':'（已具备）。'));
  if(missing)text+=en?' Provide the required attachment.':' 补齐所需附件。';
  if(pending)text+=en?' Obtain recorded approval separately.':' 另行取得并记录审批。';
  if(f.readyForReview)text+=en?' Submit for review only.':' 仅提交复核。';
 }
 return {...base(a),extension:{requirements},text};
}
