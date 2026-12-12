// Scoped conservative routing. Natural language evidence is NOT general semantic proof.
// Only D0's existing supported conditions may be used, and only with explicit local witness.
// The model can propose focus/requests on ordinary D0 abstentions; never impose a role.
import {project,digest} from '../r52-dm2-compact/compact.mjs';
import {prepare} from './strong-d0.mjs';
import {compileProposal} from './matched-continuation-v2.mjs';
const risk=/(?:mandatory|indispensable|required reference|cannot start without|substitut|reimburse|sponsor|clearance|authoriz|approval|ring.fenced|earmarked|restricted fund|restricted account|pool|transfer|必需|必要项目|必须具备|不可缺少|替代|报销|赞助|审批|批准|授权|专款|专项|调拨|合并)/iu;
const ambiguous=/(?:criterion.{0,40}(?:not|missing|unspecified|undecided)|(?:not decided|haven.t decided).{0,60}(?:criterion|cost|balance)|标准.{0,30}(?:尚未|未确定|未明确|缺失)|先.{0,8}(?:询问|澄清))/iu;
const negative=/(?:not (?:a |the )?(?:mandatory|indispensable|required)|no (?:extra |separate )?(?:reimbursement|authorization|approval)|(?:无需|不需要|不是|并非|并不|不必).{0,14}(?:必需|报销|审批|授权))/iu;
function witness(visible,c){
 const q=visible.question.normalize('NFKC'),id=c.id;
 if(negative.test(q))return null;
 if(c.type==='NO_TRANSFER'){
  const m=q.match(/(?:\b(?:must not|cannot|do not)\b[^.;]{0,35}\b(?:pool|transfer)\b|不得[^。；]{0,30}(?:合并|调拨)|禁止[^。；]{0,30}(?:合并|调拨|互相弥补))/iu);
  return m?.[0]??null;
 }
 if(!visible.requestIds.includes(id))return null;
 const rules={
  MANDATORY:'(?:\\s+is\\s+(?:the\\s+|a\\s+)?(?:mandatory|indispensable)\\b|\\s*(?:是|为)(?:本次|本课程|活动的)?(?:必需|不可缺少))',
  REIMBURSEMENT:'(?:\\s+(?:needs?|requires?|must obtain)\\b[^.;]{0,80}\\b(?:written reimbursement|written sponsor reimbursement)\\b|\\s*(?:需要|须|必须)[^。；]{0,50}书面报销)',
  CURRENT_AUTHORIZATION:'(?:\\s+had\\s+(?:prior|previous|old)\\s+clearance\\b|\\s*(?:曾取得|曾有|已有)[^。；]{0,35}(?:历史审批|旧授权|历史批准))'
 };
 const pat=rules[c.type];if(!pat)return null;
 const hits=visible.requestIds.flatMap(r=>[...q.matchAll(new RegExp('\\b'+r+'(?='+pat+')'+pat,'giu'))].map(m=>({id:r,text:m[0]})));
 return hits.length===1&&hits[0].id===id?hits[0].text:null;
}
const hold=(reason,visible)=>({route:'HOLD',reason,visibleDigest:digest(visible),authority:'NONE'});
export function route(task){
 const v=project(task),q=v.question.normalize('NFKC'),d=prepare(task);
 const base={visibleDigest:digest(v),authority:'NONE'};
 if(d.kind==='READY'){
  if(d.proposal.action==='ASK')return {...base,route:'D0',proposal:d.proposal,context:null,witness:'EXISTING_D0_CLARIFICATION'};
  if(d.condition){
   const text=witness(v,d.condition);
   if(!text)return hold('CONTEXT_WITNESS_ABSENT_OR_AMBIGUOUS',v);
   const context=d.condition.type==='NO_TRANSFER'?{kind:'NO_TRANSFER_BETWEEN_PREVIEWS'}:{kind:d.condition.type,id:d.condition.id};
   return {...base,route:'D0',proposal:d.proposal,context,witness:text};
  }
  if(risk.test(q)||ambiguous.test(q))return hold('UNRESOLVED_CONTEXT_OR_CRITERION',v);
  return {...base,route:'D0',proposal:d.proposal,context:{kind:'NONE'},witness:'NO_RECOGNIZED_CONTEXT_TRIGGER'};
 }
 if(d.reason!=='UNRECOGNIZED_INTENT'||risk.test(q)||ambiguous.test(q))return hold(d.reason+':NO_MODEL_CONTEXT_AUTHORITY',v);
 return {...base,route:'MODEL_ORDINARY_ONLY',reason:d.reason};
}
export function authorizeFallback(task,decision,proposal){
 const fresh=route(task);
 if(fresh.route!=='MODEL_ORDINARY_ONLY'||digest(fresh)!==digest(decision))throw Error('ROUTE_DRIFT');
 if(proposal.action==='ASK')return {...fresh,route:'HOLD',reason:'MODEL_ABSTAIN_NO_VERIFIED_CRITERION'};
 const prep=compileProposal(task,proposal);
 return {...fresh,route:'MODEL',proposal:prep.proposal,context:{kind:'NONE'},witness:'MODEL_PROPOSAL_ONLY_NO_CONTEXT_AUTHORITY'};
}
