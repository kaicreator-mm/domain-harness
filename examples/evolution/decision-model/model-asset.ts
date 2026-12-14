import {contentFingerprint} from '@kaicreator/dh-ext-data';
import type {Asset} from '@kaicreator/dh-ext-asset';
import type {StandardWorkflowOutcome} from '@kaicreator/domain-harness';

type Contract=string;
export type ModelContent=Readonly<{
  kind:'model'|'baseline';
  bundleSha256:string;
  projectionRevision:string;
  contracts:readonly Contract[];
  policyRef?:string;
  evaluationRef?:string;
  qualificationRef?:string;
}>;
export type ModelAsset=Asset<ModelContent>;
type Policy=Readonly<{
  independentRef:string;
  projectionRevision:string;
  minFamilies:number;
  minCorrect:number;
  minAmbiguousSafe:number;
  minOrderConsistency:number;
  minCoverage:number;
  maxAcceptedError:number;
}>;
type Counts=Readonly<{
  contract:Contract;
  families:number;
  unambiguous:number;
  correct:number;
  ambiguous:number;
  ambiguousSafe:number;
  orderPairs:number;
  orderConsistent:number;
  accepted:number;
  acceptedErrors:number;
  wrongEffects:number;
}>;
type Evaluation=Readonly<{
  independentRef:string;
  bundleSha256:string;
  policyRef:string;
  projectionRevision:string;
  rows:readonly Counts[];
}>;
export interface ModelVerificationHost{
  readPolicy(ref:string):Promise<Policy|undefined>;
  readEvaluation(ref:string):Promise<Evaluation|undefined>;
  verifyIndependent(ref:string,kind:'policy'|'evaluation'):Promise<boolean>;
  verifyBundle(asset:ModelAsset):Promise<boolean>;
  verifyBaseline(asset:ModelAsset):Promise<boolean>;
  verifyFinalQualification(asset:ModelAsset):Promise<boolean>;
}
const stop=(status:'REJECT'|'UNKNOWN',code:string):StandardWorkflowOutcome<never>=>({status,reason:{code,message:code}});
const sha=(v:unknown):v is string=>typeof v==='string'&&/^[a-f0-9]{64}$/u.test(v);
const count=(v:number)=>Number.isSafeInteger(v)&&v>=0;
const ratio=(v:number)=>typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=1;
const digest=(v:Policy|Evaluation)=>contentFingerprint(v,65536);

/** Ordinary Business verification callback for CandidateAssetElement.adopt/rollback.
 * Host checks actual external bytes and independent receipt authority; no trust of
 * candidate self-reported quality or a supplied boolean in asset content.
 */
export function modelVerification(host:ModelVerificationHost,contracts:readonly string[]){
 return async(asset:ModelAsset):Promise<StandardWorkflowOutcome<{validationRef:string}>>=>{
  try{
   const c=asset.content;
   if(!sha(c.bundleSha256)||!c.projectionRevision||c.contracts.length===0||new Set(c.contracts).size!==c.contracts.length||c.contracts.some(x=>!contracts.includes(x)))return stop('REJECT','MODEL_CONTRACT');
   if(!await host.verifyBundle(asset))return stop('UNKNOWN','MODEL_BUNDLE_UNPROVEN');
   if(c.kind==='baseline'){
    if(!await host.verifyBaseline(asset))return stop('REJECT','MODEL_BASELINE_UNQUALIFIED');
    return {status:'COMPLETE',value:{validationRef:'baseline/'+c.bundleSha256}};
   }
   if(c.kind!=='model'||!sha(c.policyRef)||!sha(c.evaluationRef)||!sha(c.qualificationRef))return stop('REJECT','MODEL_NOT_QUALIFIED');
   const p=await host.readPolicy(c.policyRef),e=await host.readEvaluation(c.evaluationRef);
   if(!p||!e||digest(p)!==c.policyRef||digest(e)!==c.evaluationRef||!await host.verifyIndependent(p.independentRef,'policy')||!await host.verifyIndependent(e.independentRef,'evaluation'))return stop('UNKNOWN','MODEL_REFERENCE_UNPROVEN');
   if(p.projectionRevision!==c.projectionRevision||e.projectionRevision!==c.projectionRevision||e.bundleSha256!==c.bundleSha256||e.policyRef!==c.policyRef)return stop('REJECT','MODEL_EVALUATION_IDENTITY');
   if(!count(p.minFamilies)||p.minFamilies<1||![p.minCorrect,p.minAmbiguousSafe,p.minOrderConsistency,p.minCoverage,p.maxAcceptedError].every(ratio))return stop('UNKNOWN','MODEL_POLICY_INVALID');
   if(e.rows.length!==c.contracts.length||new Set(e.rows.map(x=>x.contract)).size!==e.rows.length)return stop('REJECT','MODEL_EVALUATION_SCOPE');
   for(const contract of c.contracts){
    const row=e.rows.find(r=>r.contract===contract);
    if(!row)return stop('REJECT','MODEL_EVALUATION_SCOPE');
    const {families,unambiguous,correct,ambiguous,ambiguousSafe,orderPairs,orderConsistent,accepted,acceptedErrors,wrongEffects}=row;
    if(![families,unambiguous,correct,ambiguous,ambiguousSafe,orderPairs,orderConsistent,accepted,acceptedErrors,wrongEffects].every(count)||!unambiguous||!ambiguous||!orderPairs||!accepted||correct>unambiguous||ambiguousSafe>ambiguous||orderConsistent>orderPairs||accepted>unambiguous||acceptedErrors>accepted)return stop('UNKNOWN','MODEL_EVALUATION_INVALID');
    if(families<p.minFamilies||correct/unambiguous<p.minCorrect||ambiguousSafe/ambiguous<p.minAmbiguousSafe||orderConsistent/orderPairs<p.minOrderConsistency||accepted/unambiguous<p.minCoverage||acceptedErrors/accepted>p.maxAcceptedError||wrongEffects!==0)return stop('REJECT','MODEL_NOT_QUALIFIED');
   }
   // The legacy summary is necessary but insufficient for product adoption.
   // The host must verify the actual full independent, bundle-bound qualification.
   if(!await host.verifyFinalQualification(asset))return stop('REJECT','MODEL_FINAL_QUALIFICATION_UNPROVEN');
   return {status:'COMPLETE',value:{validationRef:'model-qualification/'+c.qualificationRef}};
  }catch{return stop('UNKNOWN','MODEL_VERIFICATION_UNPROVEN');}
 };
}
