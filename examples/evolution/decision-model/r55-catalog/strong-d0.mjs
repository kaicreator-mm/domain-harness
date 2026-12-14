// Same-information deterministic Catalog control; no dataset metadata or hidden world.
import { project } from '../r52-dm2-compact/compact.mjs';
import { plan, consume } from '../r53-modern-dm2/tm01_bridge.mjs';
const match=(s,re)=>re.test(s);
export function interpret(visible){
 const {question:q,requestIds:ids}=visible;
 const s=q.normalize('NFKC');
 const has=re=>match(s,re);
 const role=(a,b)=>{const x=new RegExp(a.source,a.flags.replace('i','')).test(s),y=new RegExp(b.source,b.flags.replace('i','')).test(s);return x===y?null:x?'A':'B'};
 const ask=has(/(?:criterion (?:has not|is not|is missing)|no (?:agreed |confirmed )?criterion|ask (?:which|for|the).*criterion|没有明确|依据仍未确认|先澄清|先问清|先询问|标准缺失)/iu);
 let focus,condition=null;
 if(ask)focus='clarifyCriterion';
 else if(has(/reimburse|报销/iu)){focus='budgetBoundary';condition={type:'REIMBURSEMENT',id:role(/\bA\b[^.;。；]{0,80}(?:reimburse|报销)/iu,/\bB\b[^.;。；]{0,80}(?:reimburse|报销)/iu)}}
 else if(has(/(?:prior|previous|old|expired|last term).*clearance|clearance.*(?:prior|previous|old|expired|last term)|旧授权|历史审批|上一批|旧审批/iu)){focus='budgetBoundary';condition={type:'CURRENT_AUTHORIZATION',id:role(/\bA\b[^.;。；]{0,80}(?:clearance|授权|审批)/iu,/\bB\b[^.;。；]{0,80}(?:clearance|授权|审批)/iu)}}
 else if(has(/mandatory|required reference|cannot start without|必需|必须具备|不可缺少|不能代替|不能用.*替代/iu)){focus='feasibility';condition={type:'MANDATORY',id:role(/\bA\b[^.;。；]{0,50}(?:mandatory|required|必须具备|不可缺少)|without[^.;]{0,40}\bA\b/iu,/\bB\b[^.;。；]{0,50}(?:mandatory|required|必须具备|不可缺少)|without[^.;]{0,40}\bB\b/iu)}}
 else if(has(/ring-fenced|earmarked|restricted (?:collection|grant|fund)|cannot lend|禁止互相弥补|专款|专项规则|不得先行借|不得.*补.*差额/iu)){focus='feasibility';condition={type:'NO_TRANSFER',id:null}}
 else if(has(/additional spend|A\s*[-−]\s*B|A.minus.B|expense variance|spend.*relative|多支出|支出增量|费用增量|总支出增量/iu))focus='increment';
 else if(has(/larger unused balance|larger remaining|which.*leaves more|which.*retaining more|结余较大|余额更大|剩余.*排名|结余.*比较|各自额度结余/iu))focus='largerRemaining';
 else if(has(/exact ceiling|hard cap|stated cap exactly|at the limit|boundary classification|恰好等于|硬上限|边界分类|上限内/iu))focus='budgetBoundary';
 else if(has(/what remains|unused allocation|remaining amount|reserve entry|unused balance|余额|结余/iu)&&ids.length===1)focus='remaining';
 else if(has(/feasible|eligib|quote (?:results|outcomes)|逐项|分别|合规|退回/iu)&&ids.length===2)focus='feasibility';
 else return {kind:'ABSTAIN',reason:'UNRECOGNIZED_INTENT'};
 if(condition&&condition.type!=='NO_TRANSFER'&&!ids.includes(condition.id))return {kind:'ABSTAIN',reason:'UNRESOLVED_CONTEXT_ROLE'};
 if(['increment','largerRemaining'].includes(focus)&&ids.length!==2)return {kind:'ABSTAIN',reason:'MISSING_COMPARISON'};
 return {kind:'READY',proposal:{action:ask?'ASK':'PROPOSE',focus,requestIds:ask?[]:[...ids]},condition};
}
export function prepare(task){
 const visible=project(task),decision=interpret(visible);
 if(decision.kind==='ABSTAIN')return decision;
 return {...decision,plan:plan(task,decision.proposal,visible.requestIds)};
}
export function finish(task,prepared,host){
 const visible=project(task),d=interpret(visible);
 if(d.kind!=='READY'||JSON.stringify(d.proposal)!==JSON.stringify(prepared.proposal)||JSON.stringify(d.condition)!==JSON.stringify(prepared.condition))throw Error('POLICY_DRIFT');
 const consumed=consume(task,prepared.plan,host,visible.requestIds);
 if(consumed.kind==='ASK')return {kind:'ASK',question:task.language==='zh'?'请确认本次采用哪个决策标准？':'Which decision criterion should be used?',authority:'NONE',publication:'DRAFT_ONLY'};
 const evidence=consumed.evidence, f=Object.fromEntries(evidence.map(e=>[e.requestId,e.facts]));
 const ids=Object.keys(f),eligible=ids.filter(id=>f[id].status==='COMPLETE'),rejected=ids.filter(id=>f[id].status==='REJECT');
 const both=ids.length===2&&eligible.length===2, derived={eligible,rejected};
 const focus=d.proposal.focus;
 if(focus==='remaining')derived.remainingCents=f[ids[0]].status==='COMPLETE'?f[ids[0]].remainingCents:null;
 if(focus==='increment')derived.differenceCents=both?f[ids[0]].totalCents-f[ids[1]].totalCents:null;
 if(focus==='largerRemaining')derived.largerRemaining=both?(f[ids[0]].remainingCents===f[ids[1]].remainingCents?'TIE':f[ids[0]].remainingCents>f[ids[1]].remainingCents?ids[0]:ids[1]):null;
 if(focus==='budgetBoundary'&&ids.length===1)derived.boundary=rejected.length?'OVER_CAP':f[ids[0]].remainingCents===0?'EXACT_CAP':'BELOW_CAP';
 const next=rejected.map(id=>({kind:'REVISE_CONSTRAINTS',id}));
 if(d.condition?.type==='MANDATORY')next.push({kind:eligible.includes(d.condition.id)?'MANDATORY_QUOTE_ELIGIBLE_NOT_READY':'MANDATORY_UNRESOLVED_NO_SUBSTITUTION',id:d.condition.id});
 if(d.condition?.type==='REIMBURSEMENT')next.push({kind:'VERIFY_WRITTEN_REIMBURSEMENT_NOT_COMMITTED',id:d.condition.id});
 if(d.condition?.type==='CURRENT_AUTHORIZATION')next.push({kind:'VERIFY_CURRENT_AUTHORIZATION_NOT_GRANTED',id:d.condition.id});
 if(d.condition?.type==='NO_TRANSFER')next.push({kind:'NO_TRANSFER_BETWEEN_PREVIEWS'});
 return {kind:'ADVISE',focus,evidence,derived,next,authority:'NONE',publication:'DRAFT_ONLY'};
}
