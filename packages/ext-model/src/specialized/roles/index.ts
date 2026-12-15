import type {NativeWorkflowContext,StandardWorkflowOutcome} from '@kaicreator/domain-harness';
import type {SpecializedModelElement,SpecializedInferenceRequest} from '../inference.js';

export type ModelRoleKind='operator'|'policy'|'state-estimation'|'simulation'|'evaluation';
export type RoleAuthority<K extends ModelRoleKind>=(typeof authorities)[K];
export interface ModelRoleResult<K extends ModelRoleKind,O>{readonly role:K;readonly authority:RoleAuthority<K>;readonly value:O}
export interface ModelRoleContract<M,O>{
 readonly workUnits:number;
 /** Trusted bounded projection; does not execute business effects. */
 readonly interpret:(prediction:M)=>O;
 /** Host supplies a separate admissibility check, not a claim of model accuracy. */
 readonly verify:(value:O)=>boolean;
}
const authorities={operator:'advisory-result',policy:'proposal-only','state-estimation':'estimate-not-fact',simulation:'hypothesis-not-observation',evaluation:'assessment-not-hard-guard'} as const;
const fail=(status:'FAILED'|'UNKNOWN'|'REJECT',code:string):StandardWorkflowOutcome<never>=>({status,reason:{code,message:code}});
/** Reusable role composition over a pinned model. The host owns legal nodes, actual facts, effects and terminal validation. */
export class SpecializedModelRole<K extends ModelRoleKind,I,M,O>{
 readonly role:K;readonly model:SpecializedModelElement<I,M>;
 readonly #contract:ModelRoleContract<M,O>;
 constructor(role:K,model:SpecializedModelElement<I,M>,contract:ModelRoleContract<M,O>){
  if(!Object.hasOwn(authorities,role)||!Number.isSafeInteger(contract.workUnits)||contract.workUnits<1||contract.workUnits>2147483647||typeof contract.interpret!=='function'||typeof contract.verify!=='function')throw Error('MODEL_ROLE_CONTRACT');
  this.role=role;this.model=model;this.#contract=Object.freeze({workUnits:contract.workUnits,interpret:contract.interpret,verify:contract.verify});Object.freeze(this);
 }
 async run(root:NativeWorkflowContext,request:SpecializedInferenceRequest<I>,current:()=>boolean):Promise<StandardWorkflowOutcome<ModelRoleResult<K,O>>>{
  const fresh=()=>{try{return current()===true;}catch{return false;}};
  if(root.signal.aborted)return fail('FAILED','MODEL_ROLE_CANCELLED');
  if(!fresh())return fail('UNKNOWN','MODEL_ROLE_STALE');
  // Reserve role work before admitting model work. Both use the same native ledger.
  return root.work<ModelRoleResult<K,O>>(this.#contract.workUnits,async()=>{
   const result=await this.model.infer(root,request,fresh);
   if(result.status!=='COMPLETE')return result;
   if(result.value.kind==='abstain')return fail('UNKNOWN','MODEL_ROLE_ABSTAIN');
   if(root.signal.aborted)return fail('FAILED','MODEL_ROLE_CANCELLED');
   if(!fresh())return fail('UNKNOWN','MODEL_ROLE_STALE');
   let value:O;
   try{value=this.#contract.interpret(result.value.value);if(this.#contract.verify(value)!==true)return fail('REJECT','MODEL_ROLE_GUARD');}
   catch{return fail('FAILED','MODEL_ROLE_INTERPRET');}
   if(root.signal.aborted)return fail('FAILED','MODEL_ROLE_CANCELLED');
   if(!fresh())return fail('UNKNOWN','MODEL_ROLE_STALE');
   const i=this.model.identity;
   const e=root.recordDecision({rule:'dm1-role-'+this.role,version:i.revision,applicability:i.scope,strategy:i.architecture,strategyVersion:i.artifactSha256,factsRef:request.factsRef,guardRef:request.planRef,phase:'verification',verification:'app-assertion',selected:this.role,reason:'role-output-admissible-not-business-qualification',outcomeStatus:'COMPLETE'});
   if(e.status!=='COMPLETE')return fail('FAILED','MODEL_ROLE_EVIDENCE');
   return {status:'COMPLETE',value:{role:this.role,authority:authorities[this.role],value}};
  });
 }
}
export const createOperatorRole=<I,M,O>(m:SpecializedModelElement<I,M>,c:ModelRoleContract<M,O>)=>new SpecializedModelRole('operator',m,c);
export const createPolicyRole=<I,M,O>(m:SpecializedModelElement<I,M>,c:ModelRoleContract<M,O>)=>new SpecializedModelRole('policy',m,c);
export const createStateEstimationRole=<I,M,O>(m:SpecializedModelElement<I,M>,c:ModelRoleContract<M,O>)=>new SpecializedModelRole('state-estimation',m,c);
export const createSimulationRole=<I,M,O>(m:SpecializedModelElement<I,M>,c:ModelRoleContract<M,O>)=>new SpecializedModelRole('simulation',m,c);
export const createEvaluationRole=<I,M,O>(m:SpecializedModelElement<I,M>,c:ModelRoleContract<M,O>)=>new SpecializedModelRole('evaluation',m,c);
