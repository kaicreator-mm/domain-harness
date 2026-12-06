import {createHash} from 'node:crypto';
import type {NativeWorkflowContext,StandardWorkflowOutcome,TypedDecisionElement,TypedDecisionRequest,TypedDecisionResult} from '@kaicreator/domain-harness';

/** Business-owned structured interaction evidence. This is not a model prediction,
 * reference label, effect grant, or new SDK protocol. Host authenticates the UI
 * response and owns offer lifecycle; never synthesize this from an untrusted text. */
export type DecisionOffer=Readonly<{
 id:string;revision:string;decisionId:string;factsRef:string;factsDigest:string;
 candidates:readonly string[];state:'active'|'withdrawn';
}>;
export type DecisionReply=Readonly<{
 offerId:string;revision:string;action:'accept'|'select'|'no-fit';candidateId?:string;
}>;
export type StructuredDecisionContext=Readonly<{
 offer:DecisionOffer;reply:DecisionReply;
 /** Host checks that this exact issued offer remains current in the interaction. */
 current:()=>boolean;
}>;
const canonical=(value:unknown):string=>{
 if(value===null||typeof value==='string'||typeof value==='boolean'||typeof value==='number')return JSON.stringify(value);
 if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';
 if(typeof value==='object')return '{'+Object.entries(value).sort(([a],[b])=>a<b?-1:a>b?1:0).map(([k,v])=>JSON.stringify(k)+':'+canonical(v)).join(',')+'}';
 throw Error('DECISION_CONTEXT_NOT_JSON');
};
/** Pin actual decision-time facts and eligible candidate definitions, not utterance,
 * descriptive prompt or prior text. The host must also verify session/offer identity. */
export function decisionFactsDigest(request:Pick<TypedDecisionRequest,'decisionId'|'factsRef'|'context'|'candidates'>):string{
 const context=request.context;
 if(!context||typeof context!=='object'||Array.isArray(context))throw Error('DECISION_CONTEXT_INVALID');
 const facts=Object.fromEntries(Object.entries(context).filter(([key])=>!['utterance','task','visiblePriorTurn'].includes(key)));
 return createHash('sha256').update(canonical({decisionId:request.decisionId,factsRef:request.factsRef,facts,candidates:[...request.candidates].sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0)})).digest('hex');
}
type Result=StandardWorkflowOutcome<TypedDecisionResult>;
const ask=(code:string):Result=>({status:'ASK',reason:{code,message:code}});
export function resolveStructuredDecision(request:TypedDecisionRequest,structured:StructuredDecisionContext):Result{
 try{
  const {offer,reply}=structured;
  if(!structured.current()||offer.state!=='active'||!offer.id||!offer.revision||offer.id!==reply.offerId||offer.revision!==reply.revision||
     offer.decisionId!==request.decisionId||offer.factsRef!==request.factsRef||offer.factsDigest!==decisionFactsDigest(request))return ask('DECISION_OFFER_NOT_CURRENT');
  const eligible=new Set(request.candidates.map(x=>x.id));
  if(eligible.size!==request.candidates.length||offer.candidates.length===0||new Set(offer.candidates).size!==offer.candidates.length||offer.candidates.some(x=>!eligible.has(x)))return ask('DECISION_OFFER_INVALID');
  if(reply.action==='no-fit'&&reply.candidateId===undefined)return {status:'COMPLETE',value:{kind:'abstain'}};
  if(reply.action==='accept'&&reply.candidateId===undefined&&offer.candidates.length===1)return {status:'COMPLETE',value:{kind:'choice',candidateId:offer.candidates[0]!}};
  if(reply.action==='select'&&reply.candidateId!==undefined&&offer.candidates.includes(reply.candidateId))return {status:'COMPLETE',value:{kind:'choice',candidateId:reply.candidateId}};
  return ask('DECISION_REPLY_UNRESOLVED');
 }catch{return ask('DECISION_CONTEXT_UNPROVEN');}
}
export async function decideWithStructuredContext(root:NativeWorkflowContext,request:TypedDecisionRequest,current:()=>boolean,model:TypedDecisionElement|undefined,structured:StructuredDecisionContext|undefined):Promise<Result>{
 if(!structured)return model?model.decide(root,request,current):ask('DECISION_CONTEXT_REQUIRED');
 // An invalid explicit response must not fall through to a model guess.
 // Reuse the ordinary root invocation budget, preserve application guard/confirmation.
 return root.invokeOutcome(()=>{
  if(!current())return ask('DECISION_FACTS_NOT_CURRENT');
  const result=resolveStructuredDecision(request,structured);
  return current()&&structured.current()?result:ask('DECISION_CONTEXT_NOT_CURRENT');
 });
}
