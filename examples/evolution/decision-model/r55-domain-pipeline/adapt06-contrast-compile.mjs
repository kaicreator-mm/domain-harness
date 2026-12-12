/** Controlled synthetic evidence contrast; author truth, not independent labels. */
import fs from 'node:fs';import path from 'node:path';import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';import {digest,validateTask} from '../r52-dm2-compact/compact.mjs';
const h=path.dirname(new URL(import.meta.url).pathname),read=n=>JSON.parse(fs.readFileSync(path.join(h,n))),sha=b=>createHash('sha256').update(b).digest('hex');
const seed=read('adapt04-sealed/train-supervision.json').rows;
const anchor=JSON.parse(seed[0].messages[1].content);
const proto=read('adapt05-atomic-inputs.json').rows.find(r=>r.kind==='atomic').request;
const families=[
 ['MANDATORY:A',[
 [['For this review, A is a compulsory line item','本次审查中 A 是必须保留的项目'],['For this review, A may be omitted at the reviewer’s discretion','本次审查可由评审者自行决定省略 A'],['Whether A is compulsory is awaiting a decision','A 是否必须保留仍待决定'],['The reviewer checked the title of item A','评审者核对了 A 的书名']],
 [['The binding checklist requires the inclusion of A','具有约束力的清单要求纳入 A'],['The binding checklist marks A as nonessential','具有约束力的清单将 A 标为非必需'],['The binding checklist has no resolved mandatory status for A','具有约束力的清单尚未确定 A 的必需状态'],['The checklist records the publication date of A','清单记录了 A 的出版日期']],
 [['A must appear in the final feasibility comparison','最终可行性比较必须包含 A'],['A need not appear in the final feasibility comparison','最终可行性比较不必包含 A'],['It is unresolved whether A must appear in the comparison','比较中是否必须包含 A 尚无定论'],['A has a separate entry in the comparison notes','比较记录中 A 有独立条目']],
 [['The applicable review instructions make A a required selection','适用的审查指令将 A 设为必选项'],['The applicable review instructions expressly make A optional','适用的审查指令明确将 A 设为可选项'],['The applicable instructions leave the required-or-optional status of A unsettled','适用指令未确定 A 是必选还是可选'],['The applicable instructions use the identifier A','适用指令使用标识符 A']]
 ]],
 ['MANDATORY:B',[
 [['B is indispensable under the active selection criteria','根据现行选取标准 B 不可缺少'],['The active selection criteria allow B to be excluded','现行选取标准允许排除 B'],['The active selection criteria have not settled whether B is indispensable','现行选取标准尚未确定 B 是否不可缺少'],['The active criteria name B as the second preview','现行标准将 B 称为第二项预览']],
 [['The final reviewer requires B to remain in scope','最终评审者要求 B 保留在范围内'],['The final reviewer explicitly permits dropping B from scope','最终评审者明确允许将 B 移出范围'],['The final reviewer has not settled whether B must remain in scope','最终评审者尚未确定 B 是否必须留在范围内'],['The final reviewer inspected the metadata for B','最终评审者检查了 B 的元数据']],
 [['Inclusion of B is a condition of this assessment','纳入 B 是本次评估的必要条件'],['Inclusion of B is expressly not a condition of this assessment','纳入 B 明确不是本次评估的必要条件'],['The committee is undecided whether inclusion of B is a condition','委员会尚未决定纳入 B 是否是必要条件'],['The assessment lists the identifier of B','评估记录列出了 B 的标识符']],
 [['The current selection mandate treats B as obligatory','当前选取要求将 B 视为必需'],['The current selection mandate treats B as elective','当前选取要求将 B 视为可选'],['The current selection mandate leaves B’s obligatory status undecided','当前选取要求尚未决定 B 是否必需'],['The current selection mandate uses B as a reference identifier','当前选取要求使用 B 作为参考标识符']]
 ]],
 ['NO_TRANSFER_BETWEEN_PREVIEWS',[
 [['The applicable allocation rule forbids moving funds between the two previews','适用的资金分配规则禁止在两项预览之间调拨'],['The applicable allocation rule expressly permits moving funds between the two previews','适用的资金分配规则明确允许在两项预览之间调拨'],['The applicable allocation rule leaves permission to move funds undecided','适用的资金分配规则尚未确定是否允许调拨'],['The allocation record lists the two amounts','分配记录列出了两笔金额']],
 [['Neither preview may use money earmarked for its companion','任何一项预览均不得使用另一项预览的专用款'],['Either preview may use money earmarked for its companion','任一项预览均可使用另一项预览的专用款'],['It has not been decided whether either preview may use its companion’s earmarked money','尚未决定预览是否可以使用另一项的专用款'],['The earmarked amounts have been transcribed','专用款金额已经抄录']],
 [['The current funding terms disallow cross-allocation of preview budgets','当前资金条款不允许跨预览预算分配'],['The current funding terms allow cross-allocation of preview budgets','当前资金条款允许跨预览预算分配'],['The current funding terms are unresolved on cross-allocation','当前资金条款对跨预算分配尚无定论'],['The current funding terms specify the currency of both budgets','当前资金条款说明了两笔预算的币种']],
 [['A balance remaining on one preview cannot cover the other preview’s shortage','一项预览的余额不得弥补另一项预览的不足'],['A balance remaining on one preview can cover the other preview’s shortage','一项预览的余额可以弥补另一项预览的不足'],['Permission to use one preview’s remaining balance for the other remains unsettled','是否允许用一项预览余额弥补另一项不足仍未确定'],['The record reports the remaining balance of each preview','记录报告了每项预览的余额']]
 ]],
 ['COMPARE_SEPARATE_ALLOWANCES',[
 [['The reviewer must compare each allowance separately','评审者必须分别比较各项额度'],['The reviewer is expressly not required to compare allowances separately','评审者明确不必分别比较各项额度'],['The reviewer has not decided whether separate allowance comparisons are required','评审者尚未决定是否必须分别比较额度'],['The reviewer recorded the allowance values','评审者记录了额度数值']],
 [['Individual allowance comparisons are required by the current review rule','当前评估规则要求逐项比较额度'],['Individual allowance comparisons are optional under the current review rule','当前评估规则规定逐项比较额度为可选'],['The current review rule leaves the requirement for individual allowance comparisons unresolved','当前评估规则尚未确定是否要求逐项比较额度'],['The current review record contains individual allowance amounts','当前评估记录含有各项额度金额']],
 [['Each allowance must be evaluated on its own in this report','本报告必须独立评估每项额度'],['Each allowance need not be evaluated on its own in this report','本报告不必独立评估每项额度'],['Whether each allowance must be evaluated on its own remains undecided','是否必须独立评估每项额度仍未决定'],['Each allowance has a recorded numerical value','每项额度均有记录的数值']],
 [['Separate assessment of the two allowances is a binding reporting requirement','分别评估两项额度是具有约束力的报告要求'],['Separate assessment of the two allowances is explicitly not a reporting requirement','分别评估两项额度明确不是报告要求'],['The reporting requirement for separate assessment of the two allowances has not been settled','是否要求分别评估两项额度的报告规则尚未确定'],['The report names the two allowances','报告列出了两项额度的名称']]
 ]]
];
const norm=s=>s.normalize('NFKC').trim().toLowerCase(),mask=s=>norm(s).replace(/\d+(?:\.\d+)?/g,'<n>').replace(/\s+/g,' ');
const q=new Set(),m=new Set(),typed=new Set();
function remember(t){q.add(norm(t.question));m.add(mask(t.question));typed.add(digest(t.requests))}
for(const r of seed)remember(JSON.parse(r.messages[1].content).task);
for(const r of read('adapt05-fresh-source.json').rows)remember(r.modelInput.task);
const rows=[],refs=[],groups=[];
for(const [fi,[key,patterns]] of families.entries())for(const [pi,variants] of patterns.entries()){
 const id='adapt06-ctrl-'+fi+'-'+pi,task=structuredClone(anchor.task);
 task.requests[0].request.quantity=12+fi;task.requests[1].request.quantity=17+pi;
 task.requests[0].request.budgetCents=18100+500*fi+50*pi;task.requests[1].request.budgetCents=23100+500*fi+50*pi;
 while(typed.has(digest(task.requests)))task.requests[1].request.budgetCents+=50;
 const td=digest(task.requests);typed.add(td);
 const claim=anchor.claims.find(c=>(c.kind==='MANDATORY'?'MANDATORY:'+c.id:c.kind)===key);assert(claim);
 const rawClaim={claimKey:key,claim:{kind:claim.kind,...(claim.kind==='MANDATORY'?{id:claim.id}:{})}};
 const stratum=pi===3?'AUTHOR_CONTROL_DIAGNOSTIC':'AUTHOR_TRAIN_CANDIDATE',members=[];
 for(const [i,pair] of variants.entries())for(const [li,lang] of ['en','zh'].entries()){
  const t=structuredClone(task);t.language=lang;
  const sentence=pair[li]+(li?'。':'.');
  const opening=li?'核查两个预览项目，仅出具可行性意见。':'Check both previews and provide a feasibility opinion only.';
  t.question=opening+(li?'':' ')+sentence;validateTask(t);
  assert(!q.has(norm(t.question))&&!m.has(mask(t.question)));q.add(norm(t.question));m.add(mask(t.question));
  const rid=id+'-'+i+'-'+lang;
  const atomic={domain:'catalog',task:t,span:{id:'S02',text:sentence},claim};
  for(const [format,c] of [['described',claim],['raw',rawClaim]]){
   const request={...proto,messages:[proto.messages[0],{role:'user',content:JSON.stringify({...atomic,claim:c})}]};
   rows.push({id:rid+':'+format,coordinate:rid,format,group:id,stratum,taskDigest:digest(t),request});
  }
  refs.push({id:rid,group:id,stratum,taskDigest:digest(t),claimKey:key,label:'SOUI'[i],provenance:'AUTHOR_CONSTRUCTED_EXPLICIT_CONTRAST_NOT_INDEPENDENT'});
  members.push(rid);
 }
 groups.push({id,claimKey:key,stratum,typedRequestDigest:td,members});
}
assert.equal(rows.length,256);assert.equal(refs.length,128);assert.equal(groups.length,16);
const out=process.argv[2];fs.mkdirSync(out,{recursive:true});const files={};
for(const [n,o] of Object.entries({'adapt06-visible.json':{rows,scope:'AUTHOR_CONTROL_DIAGNOSTIC',referenceAccess:'NONE'},'adapt06-author-reference.json':{rows:refs,scope:'AUTHOR_CONSTRUCTED_NOT_INDEPENDENT',fitAuthorized:false},'adapt06-lineage.json':{groups,fitAuthorized:false}})){
 const b=Buffer.from(JSON.stringify(o,null,2)+'\n');fs.writeFileSync(path.join(out,n),b);files[n]=sha(b)
}
console.log(JSON.stringify({rows:256,coordinates:128,groups:16,trainCandidates:96,diagnostic:32,labels:{S:32,O:32,U:32,I:32},files,limits:'Exact and numeric-mask question and typed payload collisions checked against sealed ADAPT04 train and scored ADAPT05 source only; author synthetic controls, no formal split or independent qualification.'}));
