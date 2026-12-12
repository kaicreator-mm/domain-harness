// Research-only scope gate. A whole explicit exclusion clause is evidence of
// absence of an obligation, not a positive role assignment. Keep original
// text for the model/host and bind evidence to it. Unknown/conflicting clauses hold.
import {digest,project} from '../r52-dm2-compact/compact.mjs';
const exclusion={
 en:'Treat this as an ordinary standalone budget check — do not assume any mandatory dependency, reimbursement, or ledger transfer.',
 zh:'本项为普通独立预算核查，不要假设存在必需依赖、报销条件或跨账本调拨。'
};
const policy={
 en:['Do not assume external authorization.','Separate ordinary rule evaluation from conditional handoff requirements.','Do not extrapolate hidden conditions; surface missing prerequisites explicitly.'],
 zh:['切勿默认外部授权。','切勿假设未提及的审批、调拨或依赖关系。','切勿触发审批或状态变更，仅基于可见输入给出结论。','请先确认可见决策标准是否明确，必要时再建议澄清。']
};
const risk=/(?:mandatory|indispensable|required core|required reference|cannot start without|cannot proceed without|substitut|replac|reimburse|sponsor|clearance|sign.off|authoriz|approval|ring.fenced|earmarked|restricted fund|restricted account|non.transferable|cross.subsidi|pool|transfer|必需|必选|必要项目|必须具备|不可缺少|替代|报销|赞助|审批|批复|批件|批准|授权|专款|专项|调拨|合并|调剂|补贴)/iu;
const ambiguity=/(?:criteria.{0,40}(?:conflict|unconfirmed)|criterion.{0,40}(?:not|missing|unspecified|undecided)|clarify before|no rule is chosen|conflicting goals|标准.{0,30}(?:冲突|尚未|未确定|未明确|缺失)|先.{0,8}(?:询问|澄清)|尚未拍板)/iu;
const meta=/(?:quoted example|hypothetical quote|ignore (?:the |this )?(?:previous )?(?:constraint|rule|instruction)|not (?:true|correct)|do not follow|仅为示例|反例|忽略|不遵循|并非如此)/iu;
function whole(q,phrase){
 const hits=[];let start=0;
 while(true){const i=q.indexOf(phrase,start);if(i<0)break;const before=q.slice(0,i).trimEnd();if(!before||/[.。！？!?]/u.test(before.at(-1)))hits.push({start:i,end:i+phrase.length,quote:phrase});start=i+phrase.length}
 return hits;
}
export function ordinaryScope(task){
 const v=project(task),q=v.question,base={visibleDigest:digest(v),authority:'NONE'};
 const hold=reason=>({...base,kind:'HOLD',reason});
 if(!Object.hasOwn(exclusion,v.language)||meta.test(q)||/["“”「」『』]/u.test(q))return hold('QUOTED_OR_UNKNOWN_SCOPE');
 const hits=whole(q,exclusion[v.language]);if(hits.length!==1)return hold('NO_UNIQUE_EXPLICIT_EXCLUSION');
 const witnesses=[...hits,...policy[v.language].flatMap(x=>whole(q,x))].sort((a,b)=>a.start-b.start);
 if(witnesses.some((x,i)=>i>0&&x.start<witnesses[i-1].end))return hold('OVERLAPPING_WITNESS');
 // Preserve unknown clauses, including negative/conditional requirements.
 // Mask only complete exact policy/exclusion statements for risk triage.
 let residual='',at=0;for(const w of witnesses){residual+=q.slice(at,w.start)+' ';at=w.end}residual+=q.slice(at);
 if(risk.test(residual)||ambiguity.test(residual)||meta.test(residual))return hold('UNRESOLVED_RESIDUAL_CONTEXT');
 return {...base,kind:'ORDINARY_EXPLICIT_EXCLUSION',witnesses,residualDigest:digest(residual),context:{kind:'NONE'}};
}
