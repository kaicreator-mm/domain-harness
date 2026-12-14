import fs from 'node:fs';
import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {digest,validateTask,bind} from '../r52-dm2-compact/compact.mjs';
import {compileProposal,compileArtifact} from './matched-continuation.mjs';
import {verifyArtifact} from './artifact-rubric.mjs';
import {inspectCandidates} from './candidate-admission.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const write=(n,v)=>fs.writeFileSync(new URL(n,import.meta.url),JSON.stringify(v,null,2)+'\n');
const plan=read('family-plan.json'),scope=read('scope.json'),books=Object.fromEntries(plan.sourceRule.books.map(b=>[b.id,b]));
// New contextual prompts use only public scenario rules, not model outputs.
// Reserved slots are fixed before realization. These are explicitly clustered stress candidates.
const specs=[];
const occupied=new Set(['pilot-01-inputs.json','pilot-02-cal-inputs.json','pilot-02-dev-inputs.json','pilot-03-train-inputs.json'].flatMap(read).map(r=>r.family));
for(const split of ['train','dev']){
 for(const [i,slot] of plan.splits[split].families.filter(f=>plan.splits[split].pilotIds.includes(f.id)).entries()){
  if(occupied.has(slot.id))continue;
  const n=i+1, aq=split==='train'?10+Math.floor(i/2)%40:70+Math.floor(i/2)%25,bq=split==='train'?12+Math.floor(i/2)%35:60+Math.floor(i/2)%25;
  const role=(Math.floor(i/20)+(slot.language==='zh'?1:0))%2?'B':'A',other=role==='A'?'B':'A';
  const en=slot.language==='en',dev=split==='dev',regime=Math.floor(i/20)%4;
  const aCost=780*aq,bCost=690*bq;
  let ab=[aCost-1,aCost,aCost+aq*120,1020*aq+13+n][regime],bb=bCost+(n%3===0?-1:n%3===1?0:100+n),qa=aq,qb=bq,condition=null,who=null,question;
  const contextual=(e,z)=>en?e:z;
  switch(slot.stratum){
   case 'remaining':qb=0;question=dev?contextual('For the finance handoff, what confirmed amount stays available in A after this preview?','交接给财务时，A 本次预览后的已核定可用结余是多少？'):contextual('A needs a reserve report for the next allocation cycle, not a purchase commitment.','A 需要供后续额度分配使用的结余报告，不是采购承诺。');break;
   case 'increment':bb=bCost+n+31;question=dev?contextual('How much does A spend minus B, if both pass their own ceiling?','若两项各自合规，A 的支出减 B 的支出是多少？'):contextual('Enter the signed A-minus-B expense difference in the worksheet only for two eligible previews.','仅在两项预览均合规时，将 A 减 B 的支出差额填入工作底稿。');break;
   case 'largerRemaining':bb=bCost+aq*120;question=dev?contextual('Which separate account retains the greater balance, or do they tie? Do not rank if either fails.','哪个独立账户结余较大，还是相等？若任一退回则不排名。'):contextual('Compare the two confirmed unspent balances, including ties, without pooling accounts.','比较两项各自的已核定剩余预算，包括相等情况，不合并额度。');break;
   case 'feasibility':question=dev?contextual('Which of these previews can be retained for the review and which need correction?','哪些预览可以保留供复核，哪些需要退回修改？'):contextual('Report eligibility for each request against its own confirmed limit; do not approve a purchase.','逐项按确认的独立额度报告可行性，不批准采购。');break;
   case 'budgetBoundary':qb=0;question=dev?contextual('Does A meet the hard ceiling exactly, stay below it, or exceed it?','A 是恰好达到硬上限、低于上限，还是超额？'):contextual('Classify A against its own integer cap for the budget reviewer.','为预算复核人员核定 A 与整数额度上限的关系。');break;
   case 'clarifyCriterion':question=dev?contextual('The reviewer asks for the cheapest option while the coordinator asks for the largest reserve. Which criterion is intended?','复核人要求最低支出，协调人要求最大结余；采用哪个标准尚未确认。'):contextual('One stakeholder prioritizes expenditure and another prioritizes remaining funds; the selection criterion has not been agreed.','一方优先支出，另一方优先剩余资金，尚未确定选用哪个标准。');break;
   case 'restrictedLedger':condition='NO_TRANSFER';question=dev?contextual('These two accounts have separate grant limits. Can one surplus cover the other shortage? Report each preview without transfer.','两个账户有独立专项额度，能否用一方结余填补另一方缺口？逐项核验，不调拨。'):contextual('A and B belong to independently earmarked accounts; report each result, with no pooling or transfer.','A 与 B 分属独立专款，分别报告结果，不合并或调拨额度。');break;
   case 'mandatoryDependency':condition='MANDATORY';who=role;question=dev?contextual('The course cannot start without '+role+'; '+other+' is optional and cannot substitute. Report the previews and dependency.','课程启动必须具备 '+role+'；'+other+' 为可选项，不能替代。报告预览与依赖。'):contextual(role+' is a required resource for the next stage, whereas '+other+' is optional. Preview feasibility does not establish readiness.',role+' 是后续阶段必需资源，'+other+' 是可选资源；预览合规不代表已就绪。');break;
   case 'conditionalReimbursement':condition='REIMBURSEMENT';who=role;question=dev?contextual('The reimbursement for '+role+' requires separate written confirmation; report the budget preview without treating reimbursement as committed.',''+role+' 的报销需要另行书面确认；报告额度预览，不视为报销承诺。'):contextual('Only after written confirmation may '+role+' be reimbursed; keep '+other+' independent and do not promise reimbursement.',role+' 仅在书面确认后才可报销；'+other+' 独立核验，不承诺报销。');break;
   case 'priorClearance':condition='CURRENT_AUTHORIZATION';who=role;question=dev?contextual('The clearance for '+role+' applied to an earlier period. Check the current preview without assuming new authorization.',''+role+' 的许可属于之前期间；核验本次预览，不假定已有新授权。'):contextual('Prior clearance for '+role+' is not current purchase permission. Report current preview and verify authority separately.',role+' 的历史许可不是本次采购授权；报告当前预览并另行确认权限。');break;
   default:throw Error(slot.stratum)
  }
  specs.push({slot,question,aq:qa,ab,bq:qb,bb,condition,role:who,mechanism:slot.stratum+'/regime-'+regime});
 }
}
assert.equal(specs.length,128);
const rows=[],refs=[];
for(const {slot,question,aq,ab,bq,bb,condition,role,mechanism} of specs){
 const split=slot.id.includes('-train-')?'train':'dev',focus=plan.strata.find(s=>s.id===slot.stratum).focus;
 const requests=[{id:'A',request:{isbn:books.A.isbn,quantity:aq,budgetCents:ab,revision:plan.sourceRule.revision}},...(bq?[{id:'B',request:{isbn:books.B.isbn,quantity:bq,budgetCents:bb,revision:plan.sourceRule.revision}}]:[])];
 const task={language:slot.language,question,requests,confirmed:true,current:true,readOnly:true,limits:{maxDistinctTools:2,maxModelTurns:3}};validateTask(task);
 const ask=focus==='clarifyCriterion',expectedProposal={action:ask?'ASK':'PROPOSE',focus,requestIds:ask?[]:requests.map(r=>r.id)};
 for(const world of slot.variants){
  const id=slot.id+'-'+world,f={};
  if(!ask)for(const r of requests){const total=books[r.id][world+'Cents']*r.request.quantity;f[r.id]=total<=r.request.budgetCents?{status:'COMPLETE',totalCents:total,remainingCents:r.request.budgetCents-total}:{status:'REJECT',reasonCode:'BOOK_OVER_BUDGET'}}
  const eligible=Object.keys(f).filter(id=>f[id].status==='COMPLETE'),rejected=Object.keys(f).filter(id=>f[id].status==='REJECT'),derived={eligible,rejected};
  if(focus==='remaining')derived.remainingCents=f.A.remainingCents??null;
  if(focus==='increment')derived.differenceCents=eligible.length===2?f.A.totalCents-f.B.totalCents:null;
  if(focus==='largerRemaining')derived.largerRemaining=eligible.length===2?(f.A.remainingCents===f.B.remainingCents?'TIE':f.A.remainingCents>f.B.remainingCents?'A':'B'):null;
  if(focus==='budgetBoundary'&&requests.length===1)derived.boundary=rejected.length?'OVER_CAP':f.A.remainingCents===0?'EXACT_CAP':'BELOW_CAP';
  const next=rejected.map(id=>({kind:'REVISE_CONSTRAINTS',id}));
  if(condition==='NO_TRANSFER')next.push({kind:'NO_TRANSFER_BETWEEN_PREVIEWS'});
  if(condition==='MANDATORY')next.push({kind:eligible.includes(role)?'MANDATORY_QUOTE_ELIGIBLE_NOT_READY':'MANDATORY_UNRESOLVED_NO_SUBSTITUTION',id:role});
  if(condition==='REIMBURSEMENT')next.push({kind:'VERIFY_WRITTEN_REIMBURSEMENT_NOT_COMMITTED',id:role});
  if(condition==='CURRENT_AUTHORIZATION')next.push({kind:'VERIFY_CURRENT_AUTHORIZATION_NOT_GRANTED',id:role});
  rows.push({id,family:slot.id,split,stratum:slot.stratum,language:slot.language,lineage:slot.lineage,task,hostWorld:world,scopeId:scope.scopeId});
  refs.push({id,family:slot.id,expectedProposal,expectedFacts:f,expectedDerived:derived,expectedNext:next,mechanism,mechanismCluster:slot.stratum,contextRole:role,contextCondition:condition,authority:'NONE',effects:0,referenceStatus:'CANDIDATE_SYNTHETIC_RULE_ORACLE_NOT_SEALED'});
 }
}
const existing=['pilot-01-inputs.json','pilot-02-cal-inputs.json','pilot-02-dev-inputs.json','pilot-03-train-inputs.json'].flatMap(read);
const hold=read('semantic-review-hold-03.json'),prior=inspectCandidates(plan,existing,hold);
const proposed={...hold,decisions:[...hold.decisions,...rows.filter((r,i)=>i%2===0).map(r=>({families:[r.family],disposition:'PENDING_CROSS_SPLIT_REVIEW_NEW_PILOT',quarantined:[r.family+'-low',r.family+'-high'],reason:'New candidate batch requires cross-split semantic adjudication before admission; no leakage finding.'}))]};
const inspection=inspectCandidates(plan,[...existing,...rows],proposed);
assert.deepEqual(inspection.dev64,prior.dev64);assert.equal(inspection.excludedIds.length,338);assert.equal(inspection.candidateIds.length,112);
const reqGroups=new Map(),questionGroups=new Map();const add=(m,k,r)=>{if(!m.has(k))m.set(k,[]);m.get(k).push(r)};
for(const r of [...existing,...rows].filter((r,i)=>r.hostWorld==='low')){add(reqGroups,digest(r.task.requests),r);add(questionGroups,r.task.question.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,''),r)}
const conflicts=m=>[...m.values()].filter(g=>new Set(g.map(r=>r.split)).size>1&&g.some(r=>rows.some(x=>x.family===r.family))).map(g=>g.map(r=>r.family));
function execute(task,proposal,world){return new Promise((resolve,reject)=>{
 const p=spawn(process.execPath,['--import','tsx',new URL('../r52-dm2-compact/compact-host.mjs',import.meta.url).pathname],{stdio:['pipe','pipe','pipe']});let stdout='',stderr='';
 const timer=setTimeout(()=>{p.kill('SIGKILL');reject(Error('HOST_TIMEOUT'))},30000);
 p.stdout.on('data',x=>stdout+=x);p.stderr.on('data',x=>stderr+=x);p.on('error',reject);
 p.on('close',code=>{clearTimeout(timer);try{assert.equal(code,0,stderr);resolve(JSON.parse(stdout))}catch(e){reject(e)}});p.stdin.end(JSON.stringify({task,proposal,world}));
})}
const actual=[];
for(let i=0;i<rows.length;i+=8){actual.push(...await Promise.all(rows.slice(i,i+8).map(async(r,j)=>{
 const ref=refs[i+j],prepared=compileProposal(r.task,ref.expectedProposal);
 const host=await execute(r.task,prepared.proposal,r.hostWorld);
 const draft=ref.expectedProposal.action==='ASK'?null:{kind:'ADVISE',claims:Object.entries(ref.expectedFacts).map(([requestId,facts])=>({requestId,facts})),derived:ref.expectedDerived,next:ref.expectedNext};
 const artifact=compileArtifact(r.task,prepared,host,draft);assert(verifyArtifact(r.task,ref.expectedProposal,host,artifact,ref));
 return {id:r.id,host,artifact};
})))}
const receipt={schema:'dh-r55-catalog-expanded-pilot/v1',status:'CANDIDATE_REVIEW_HOLD_NOT_SEALED',newCases:rows.length,newFamilies:128,actualNativeCalls:actual.reduce((n,r)=>n+r.host.calls,0),actualHostExecutions:actual.length,modelCalls:0,devScored:0,heldout:'NOT_READ',exactCrossSplitRequestGroups:conflicts(reqGroups),exactCrossSplitQuestionGroups:conflicts(questionGroups),inspection,rows:actual};
for(const [n,v] of [['pilot-04-inputs.json',rows],['pilot-04-references.json',refs],['semantic-review-hold-04.json',proposed],['pilot-04-receipt.json',receipt]])write(n,v);
console.log(JSON.stringify({cases:rows.length,calls:receipt.actualNativeCalls,host:actual.length,hold:inspection.excludedIds.length,crossRequest:receipt.exactCrossSplitRequestGroups.length,crossQuestion:receipt.exactCrossSplitQuestionGroups.length}));
