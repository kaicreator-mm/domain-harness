// Narrow research witness grammar, not a production semantic parser.
// A selected context is never evidence by itself. Bind explicit source spans,
// enforce the same guard before dispatch and at rendering, and preserve focus.
import assert from 'node:assert/strict';
import {digest,project} from '../r52-dm2-compact/compact.mjs';
import {ordinaryScope} from './ordinary-scope-evidence.mjs';
import {compileProposal,compileArtifact} from './matched-continuation-v2.mjs';
import {renderBrief} from './business-brief.mjs';
const patterns=[
 ['COMPARE_SEPARATE_ALLOWANCES',null,'en',/Compare unspent margins of separate reserves A and B for [a-z ]+ to see which holds more room \(or ties\)\.|Without pooling accounts, determine whether preview A or B for [a-z ]+ leaves a bigger leftover cushion\./g],
 ['COMPARE_SEPARATE_ALLOWANCES',null,'zh',/在严禁合并账户的前提下，比较[^。！？]{1,60}预览A和B哪项留存的结余缓冲更大（或持平）。|分别测算[^。！？]{1,60}预览A与B的独立剩余额度，判断哪一方余量更充裕。/g],
 ['CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED',null,'en',/An archived approval from last term covered earlier [a-z ]+; check today's previews A and B without treating old clearance as active\.|Re-verify [a-z ]+ previews A and B under current caps and note that expired prior sign-off requires fresh approval\./g],
 ['CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED',null,'zh',/依据当前报价核查[^。！？]{1,60}预览A与B，说明历史批复已失效、须另行获取当期审批。|上期旧批件曾批准过往批[^。！？]{1,60}，现请按今日限额重核预览A与B且勿把旧批件当现行授权。/g],
 ['MANDATORY','A','en',/Preview A is the required core [a-z ]+ and B is an optional add-on; confirm B cannot replace A if A exceeds its cap\. Item A is not optional \(cannot proceed without A\), whereas item B is elective\./g],
 ['MANDATORY','A','zh',/预览A为必选主项、B为可选配项，请核验并明确A超支时不得以B替代。\s*A并非可选项（缺少A不可执行），B为可选增配项。/g],
 ['REIMBURSEMENT','B','en',/Preview B for [a-z ]+ relies on an unsigned external sponsor pledge while A has its own cap; review both cautiously\. Only item B is not excluded from conditional reimbursement; item A stays on the base cap\./g],
 ['NO_TRANSFER_BETWEEN_PREVIEWS',null,'en',/Evaluate separate non-transferable ledgers for [a-z ]+ previews A and B; never cross-subsidize\./g],
 ['NO_TRANSFER_BETWEEN_PREVIEWS',null,'zh',/独立核验[^。！？]{1,60}预览A与B两条不可调剂的专款台账，严禁跨科目补贴。/g]
];
// Exact full neutral policy statements only. Do not erase unknown clauses.
const neutral=[
 'Treat this as an ordinary standalone budget check — do not assume any mandatory dependency, reimbursement, or ledger transfer.',
 'Do not assume external authorization.',
 'Separate ordinary rule evaluation from conditional handoff requirements.',
 'Distinguish ordinary policy checks from conditional obligations without guessing.',
 'Treat negative and double-negative clauses literally without inventing extra rules.',
 '本项为普通独立预算核查，不要假设存在必需依赖、报销条件或跨账本调拨。',
 '切勿默认外部授权。','切勿假设未提及的审批、调拨或依赖关系。',
 '切勿触发审批或状态变更，仅基于可见输入给出结论。',
 '请先确认可见决策标准是否明确，必要时再建议澄清。'
];
const risk=/(?:mandatory|indispensable|required core|required reference|cannot start without|cannot proceed without|substitut|replac|reimburse|sponsor|clearance|sign.off|authoriz|approval|ring.fenced|earmarked|restricted fund|restricted account|non.transferable|cross.subsid|pool|transfer|必需|必选|必要项目|必须具备|不可缺少|替代|报销|赞助|审批|批复|批件|批准|授权|专款|专项|调拨|合并|调剂|补贴)/iu;
const ambiguous=/(?:quoted example|hypothetical quote|ignore|not (?:true|correct)|do not follow|criterion.{0,40}(?:missing|unspecified|undecided)|criteria.{0,40}conflict|仅为示例|反例|忽略|不遵循|并非如此|标准.{0,30}(?:冲突|尚未|未确定|未明确|缺失))/iu;
const exact=(a,b)=>digest(a)===digest(b);
export function groundContext(task,proposal,context){
 const v=project(task),q=v.question,hold=reason=>({status:'HOLD',reason});
 if(proposal.action!=='PROPOSE')return hold('NOT_PREVIEW');
 if(!context||context.kind==='UNRESOLVED')return hold('MODEL_UNRESOLVED');
 if(ambiguous.test(q)||/["“”「」『』]/u.test(q))return hold('AMBIGUOUS_OR_QUOTED');
 const hits=[];
 for(const [kind,id,lang,re] of patterns)if(lang===v.language)for(const m of q.matchAll(re))hits.push({context:id?{kind,id}:{kind},start:m.index,end:m.index+m[0].length,quote:m[0]});
 if(hits.length>1)return hold('MULTIPLE_WITNESSES');
 if(hits.length===0){
  const s=ordinaryScope(task);
  if(context.kind!=='NONE'||Object.keys(context).length!==1||s.kind!=='ORDINARY_EXPLICIT_EXCLUSION')return hold('NO_SUPPORTED_WITNESS');
  // Narrow ordinary gate alone is not sufficient for allowance semantics.
  if(/separate reserves|independent allowance|independent remaining|独立剩余|独立额度|单独额度/iu.test(q))return hold('ALLOWANCE_SCOPE_UNRESOLVED');
  return {status:'GROUNDED',context:{kind:'NONE'},witnesses:s.witnesses,visibleDigest:digest(v),authority:'NONE'};
 }
 const h=hits[0];if(!exact(context,h.context))return hold('CONTEXT_MISMATCH_OR_OMISSION');
 // All positive patterns in this limited grammar concern both previews.
 if(!exact([...proposal.requestIds].sort(),['A','B'])||!exact([...v.requestIds].sort(),['A','B']))return hold('INCOMPLETE_REQUEST_SCOPE');
 let residual=q.slice(0,h.start)+' '+q.slice(h.end);
 for(const clause of neutral)residual=residual.replaceAll(clause,' ');
 if(risk.test(residual)||ambiguous.test(residual))return hold('UNRESOLVED_RESIDUAL_CONTEXT');
 return {status:'GROUNDED',context:structuredClone(context),witnesses:[{start:h.start,end:h.end,quote:h.quote}],visibleDigest:digest(v),authority:'NONE'};
}
export function compileOrthogonal(task,proposal,host,draft,ground){
 assert.equal(ground.status,'GROUNDED');assert.deepEqual(ground,groundContext(task,proposal,ground.context),'GROUND_DRIFT');
 assert(draft.next.every(x=>x.kind==='REVISE_CONSTRAINTS'),'NO_UNVERIFIED_CONTEXT_ACTION');
 const base=compileArtifact(task,compileProposal(task,proposal),host,draft);
 return {schema:'dh-r55-orthogonal-continuation/v1',base,ground,authority:'NONE',publication:'DRAFT_ONLY'};
}
export function renderOrthogonal(task,proposal,host,art){
 const b=art.base,draft={kind:'ADVISE',claims:b.evidence.map(e=>({requestId:e.requestId,facts:e.facts})),derived:b.derived,next:b.next};
 assert.deepEqual(art,compileOrthogonal(task,proposal,host,draft,art.ground),'ARTIFACT_DRIFT');
 const brief=renderBrief(task,proposal,host,b),c=art.ground.context,id=c.id,eligible=b.derived.eligible.includes(id),zh=task.language==='zh';
 if(c.kind==='NONE')return {...brief,artifactDigest:digest(art)};
 const pair={
  COMPARE_SEPARATE_ALLOWANCES:['Compare the verified remaining allowances separately; do not pool them.','分别比较已核验结余，不合并额度。'],
  NO_TRANSFER_BETWEEN_PREVIEWS:['Do not transfer or pool the separate allowances.','不得调拨或合并各自独立额度。'],
  CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED:['Prior clearance is not current authorization. Verify current authorization and its applicable scope separately before any authorized action; no item-specific authorization is established.','历史审批不是现行授权。后续须授权的操作前另行核实当期授权及范围；未确认特定请求已获授权。'],
  MANDATORY:eligible?[id+' is mandatory; eligible preview does not establish readiness.',id+' 是必需项；预览合规不代表已具备启动条件。']:[id+' is mandatory and unresolved; the optional item cannot substitute.',id+' 是尚未解决的必需项；可选项不能替代。'],
  REIMBURSEMENT:eligible?['Seek separate written reimbursement confirmation for '+id+'; no reimbursement is committed.','另行核实 '+id+' 的书面报销条件；尚无报销承诺。']:['Revise and re-preview '+id+' first; if eligible, separately verify written reimbursement. No commitment.','先修订 '+id+' 并重新预览，合规后另行核实书面报销条件；无报销承诺。']
 }[c.kind];assert(pair,'UNSUPPORTED_RENDER');
 return {...brief,lines:[...brief.lines.slice(0,-1),{key:'context:'+c.kind,text:pair[zh?1:0],evidenceIds:b.evidence.filter(e=>!id||e.requestId===id).map(e=>e.id),visibleWitness:art.ground.witnesses},brief.lines.at(-1)],artifactDigest:digest(art)};
}
