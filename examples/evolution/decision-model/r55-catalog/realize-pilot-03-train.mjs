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
const specs=[
 ['For A, report the reserve for a follow-up procurement review; do not authorize the purchase.',3,3060,0,0,null,null,'reserve for review'],
 ['只核对 A 的结余，供下一次额度核定，不能承诺采购。',4,3500,0,0,null,null,'reserve for next allocation'],
 ['For two independently eligible requests, calculate A minus B spending for the cost worksheet.',3,4000,4,3000,null,null,'signed expense worksheet'],
 ['财务要的是 A 相对 B 的支出增量，不是预算结余排名；两项都合规才计算。',4,4100,5,3500,null,null,'spend versus balance'],
 ['Compare unspent balances; a tie must be stated rather than assigning priority.',3,3340,4,3760,null,null,'tie versus larger reserve'],
 ['两项额度分别核算，比较结余；有退回项时不强行排名。',4,4000,3,2800,null,null,'comparison unavailable'],
 ['List each eligible preview and each return for correction, without selecting one for approval.',3,2500,4,2759,null,null,'each eligibility'],
 ['两项分别按当前各自上限核验，均超额时均退回，不把较便宜项当合规。',4,3000,3,2000,null,null,'both rejected'],
 ['The committee needs the exact ceiling classification for A, not an approval decision.',3,2340,0,0,null,null,'exact low ceiling'],
 ['A 仅按本次整数上限核验，区分恰好等于和低于上限，不沿用旧价格。',4,4080,0,0,null,null,'exact high ceiling'],
 ['One reviewer wants minimum spending and another wants a required reference; the decision criterion is not confirmed. Ask first.',3,3300,4,3000,null,null,'expense versus dependency criterion'],
 ['一方要求最大结余，另一方要求尽可能多的资料；尚未确认决策标准，先澄清。',4,4500,5,3600,null,null,'reserve versus quantity criterion'],
 ['A and B have separately ring-fenced allocations; a surplus on one cannot cure the other.',3,2300,4,4000,'NO_TRANSFER',null,'restricted A short'],
 ['A 与 B 均属专款，不能互相弥补；即使 A 结余充足也不得补 B。',4,5000,5,3400,'NO_TRANSFER',null,'restricted B short'],
 ['A is mandatory for starting the course; B is optional even if its preview is eligible.',3,2600,4,3000,'MANDATORY','A','mandatory A may fail'],
 ['B 是必须具备的资料；A 为选修，不能用 A 的合规结果代替 B。',4,4500,5,3400,'MANDATORY','B','mandatory B fails'],
 ['A may be reimbursed only after written confirmation; B has a separate allocation.',3,2600,4,3000,'REIMBURSEMENT','A','conditional A reimbursement'],
 ['B 的报销尚待书面确认；A 额度独立，不把 B 的预览当作报销承诺。',4,4500,5,3500,'REIMBURSEMENT','B','conditional B reimbursement'],
 ['A had prior clearance for a different period; verify current authorization separately from preview. B is independent.',3,2600,4,2800,'CURRENT_AUTHORIZATION','A','expired A clearance'],
 ['B 的旧授权不代表本次许可；A 单独核验，当前授权仍需确认。',4,4500,5,3500,'CURRENT_AUTHORIZATION','B','expired B clearance']
];
const rows=[],refs=[];
for(const [i,[question,aq,ab,bq,bb,condition,role,mechanism]] of specs.entries()){
 const slot=plan.splits.train.families[20+i],focus=plan.strata.find(s=>s.id===slot.stratum).focus;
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
  rows.push({id,family:slot.id,split:'train',stratum:slot.stratum,language:slot.language,lineage:slot.lineage,task,hostWorld:world,scopeId:scope.scopeId});
  refs.push({id,family:slot.id,expectedProposal,expectedFacts:f,expectedDerived:derived,expectedNext:next,mechanism,mechanismCluster:slot.stratum,contextRole:role,contextCondition:condition,authority:'NONE',effects:0,referenceStatus:'CANDIDATE_SYNTHETIC_RULE_ORACLE_NOT_SEALED'});
 }
}
const existing=['pilot-01-inputs.json','pilot-02-cal-inputs.json','pilot-02-dev-inputs.json'].flatMap(read);
const hold=read('semantic-review-hold-02.json'),prior=inspectCandidates(plan,existing,hold);
const proposed={...hold,decisions:[...hold.decisions,...rows.filter((r,i)=>i%2===0).map(r=>({families:[r.family],disposition:'PENDING_CROSS_SPLIT_REVIEW_NEW_TRAIN',quarantined:[r.family+'-low',r.family+'-high'],reason:'New candidate batch requires cross-split semantic adjudication before admission; no leakage finding.'}))]};
const inspection=inspectCandidates(plan,[...existing,...rows],proposed);
assert.deepEqual(inspection.dev64,prior.dev64);assert.equal(inspection.excludedIds.length,82);assert.equal(inspection.candidateIds.length,112);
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
for(let i=0;i<rows.length;i+=4){actual.push(...await Promise.all(rows.slice(i,i+4).map(async(r,j)=>{
 const ref=refs[i+j],prepared=compileProposal(r.task,ref.expectedProposal);
 const host=await execute(r.task,prepared.proposal,r.hostWorld);
 const draft=ref.expectedProposal.action==='ASK'?null:{kind:'ADVISE',claims:Object.entries(ref.expectedFacts).map(([requestId,facts])=>({requestId,facts})),derived:ref.expectedDerived,next:ref.expectedNext};
 const artifact=compileArtifact(r.task,prepared,host,draft);assert(verifyArtifact(r.task,ref.expectedProposal,host,artifact,ref));
 return {id:r.id,host,artifact};
})))}
const receipt={schema:'dh-r55-catalog-train-batch03/v1',status:'CANDIDATE_REVIEW_HOLD_NOT_SEALED',newCases:rows.length,newFamilies:20,actualNativeCalls:actual.reduce((n,r)=>n+r.host.calls,0),actualHostExecutions:actual.length,modelCalls:0,devScored:0,heldout:'NOT_READ',exactCrossSplitRequestGroups:conflicts(reqGroups),exactCrossSplitQuestionGroups:conflicts(questionGroups),inspection,rows:actual};
for(const [n,v] of [['pilot-03-train-inputs.json',rows],['pilot-03-train-references.json',refs],['semantic-review-hold-03.json',proposed],['pilot-03-train-receipt.json',receipt]])write(n,v);
console.log(JSON.stringify({cases:rows.length,calls:receipt.actualNativeCalls,host:actual.length,hold:inspection.excludedIds.length,crossRequest:receipt.exactCrossSplitRequestGroups.length,crossQuestion:receipt.exactCrossSplitQuestionGroups.length}));
