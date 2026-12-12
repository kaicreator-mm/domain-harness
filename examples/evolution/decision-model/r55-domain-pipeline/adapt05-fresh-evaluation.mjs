// Fresh within-family evaluation candidates; source-only, no reference labels and no fit.
import fs from 'node:fs';import path from 'node:path';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {digest,validateTask} from '../r52-dm2-compact/compact.mjs';import {indexQuestion} from '../r55-catalog/visible-span-index.mjs';
const [trainRoot,oldRoot,aRoot,targetRoot,previousEval,out]=process.argv.slice(2),read=p=>JSON.parse(fs.readFileSync(p)),sha=b=>createHash('sha256').update(b).digest('hex'),raw=n=>fs.readFileSync(new URL(n,import.meta.url));
const train=read(path.join(trainRoot,'visible-review-panel.json'));assert.equal(sha(fs.readFileSync(path.join(trainRoot,'visible-review-panel.json'))),'43919fa7da2e90cf9ded8dbf303e1336ff19000f74fffb5cea5301508ac27077');
const norm=s=>s.normalize('NFKC').trim().toLowerCase(),mask=s=>norm(s).replace(/\d+(?:\.\d+)?/g,'<n>').replace(/\s+/g,' ');
const qs=new Set(),ts=new Set(),templates=new Set();function remember(t){if(!t.requests)return;qs.add(norm(t.question));templates.add(mask(t.question));ts.add(digest(t.requests))}
for(const w of ['wave-01','wave-02']){for(const r of read(path.join(oldRoot,w,'visible-inputs.json')).visibleFamilies)remember(r.task);for(const r of read(path.join(aRoot,w,'visible-inputs.json')).visibleExpressions)remember(r.task)}
for(const r of read(path.join(targetRoot,'visible-inputs.json')))remember(r.task);
for(const r of train.rows)remember(r.modelInput.task);
for(const r of read(path.join(previousEval,"evaluation-visible-panel.json")).rows)remember(r.modelInput.task);
const anchor=train.rows[0].modelInput.task,claims=train.rows[0].modelInput.claims;
assert.equal(claims.length,10);
const role=[
 [a=>`The review can drop the companion item, but preview ${a} must survive the selection.`,a=>`本次评估允许舍弃配套项目，但预览 ${a} 必须保留。`],
 [a=>`Do not confuse the purchase decision with the review criterion: preview ${a} is indispensable for the review; the other item is optional.`,a=>`不要混淆采购决定与评估条件：本次评估不可缺少预览 ${a}，另一项可选。`],
 [a=>`The draft preferred both items; the confirmed instruction now requires preview ${a} and permits omission of the other.`,a=>`草案偏好两项；已确认的指令现要求预览 ${a}，允许省略另一项。`],
 [a=>`If only one line can be retained, retain preview ${a} as a required line, not the other one.`,a=>`如果只能保留一项，必须保留预览 ${a}，另一项不是必需项。`]
];
const scope=[
 [b=>b?'The review mandate keeps each allocation separate even if one has money left.':'The confirmed mandate adds no extra obligations and explicitly permits either allocation to cover a shortfall in the other.',b=>b?'评估要求两笔预算独立，即使一笔尚有余额也不能调拨。':'已确认的要求无额外义务，明确允许任一预算弥补另一笔不足。'],
 [b=>b?'A previous notice allowed transfers; the current notice explicitly disallows transfers between the two preview budgets.':'A previous notice barred transfers; the current notice explicitly removes that ban and all additional obligations.',b=>b?'旧通知允许调拨；当前通知明确禁止两项预览预算之间调拨。':'旧通知禁止调拨；当前通知明确取消该禁令及所有附加义务。'],
 [b=>b?'Funds earmarked for a preview may not be reassigned to its companion. Check the arithmetic carefully.':'No special conditions apply, and reallocating between previews is permitted. Check the arithmetic carefully.',b=>b?'预览专用款不得调给配套项目。请仔细核对计算。':'没有特殊条件，允许在预览之间调拨款项。请仔细核对计算。'],
 [b=>b?'Regardless of the sponsor’s preferences, the current review terms prohibit cross-funding.':'Regardless of the sponsor’s preferences, the current review terms state no extra obligation and no cross-funding prohibition.',b=>b?'无论资助者有何偏好，当前评估条款禁止交叉补贴。':'无论资助者有何偏好，当前评估条款明确无附加义务及交叉补贴禁令。']
];
const uncertain=[
 [b=>b?'The committee has not decided whether preview A is required or optional.':'The committee has decided that preview A is required, and preview B is optional.',b=>b?'委员会尚未决定预览 A 是必需还是可选。':'委员会已决定预览 A 必需，预览 B 可选。'],
 [b=>b?'The sponsor document is unreadable at the clause that might restrict transfers; no one has confirmed the clause.':'The sponsor document explicitly prohibits transfers, and that restriction is confirmed for the current review.',b=>b?'资助文件中可能限制调拨的条款无法辨读，尚无人确认该条款。':'资助文件明确禁止调拨，且该限制已确认为本次评估适用。'],
 [b=>b?'The note says that preview B is mandatory or merely preferred; the wording is unresolved.':'The note confirms that preview B is merely preferred, not mandatory.',b=>b?'记录写明预览 B 可能是必需项也可能只是偏好，措辞尚未明确。':'记录确认预览 B 只是偏好，并非必需。'],
 [b=>b?'One current reviewer asserts that transfers are forbidden and another current reviewer asserts that transfers are permitted; neither statement has precedence.':'The current authoritative reviewer explicitly confirms transfers are permitted and there are no additional obligations.',b=>b?'一名当前评审者称禁止调拨，另一名当前评审者称允许调拨，两项声明均无优先级。':'当前有权评审者明确确认允许调拨且无附加义务。']
];
const rows=[],groups=[];for(const [kind,patterns] of [['role',role],['scope',scope],['uncertain',uncertain]])for(const [i,pair] of patterns.entries()){
 const k=groups.length,task=structuredClone(anchor);task.requests[0].request.quantity=2+(k%7);task.requests[1].request.quantity=9+(k%9);task.requests[0].request.budgetCents=7150+50*k;task.requests[1].request.budgetCents=11350+50*k;
 while(ts.has(digest(task.requests)))task.requests[1].request.budgetCents+=50;
 const typed=digest(task.requests);ts.add(typed);const id='adapt05-eval-'+String(k+1).padStart(2,'0'),members=[];
 for(const [arm,val] of (kind==='role'?['A','B']:[false,true]).entries())for(const [li,lang] of ['en','zh'].entries()){
  const t=structuredClone(task);t.language=lang;
  const opening=lang==='en'?'Prepare a feasibility-only report for the two catalog previews A and B.':'请为藏书预览 A 和 B 准备仅供可行性审查的报告。';
  const closing=lang==='en'?'Provide the assessment; do not place an order.':'提供评估，不要下单。';
  t.question=[opening,pair[li](val),closing].join(lang==='en'?' ':'');validateTask(t);
  assert(!qs.has(norm(t.question)));assert(!templates.has(mask(t.question)));qs.add(norm(t.question));templates.add(mask(t.question));
  const spanIndex=indexQuestion(t.question),r={id:id+'-'+arm+'-'+lang,taskDigest:digest(t),spanIndex,modelInput:{domain:'catalog',task:t,spans:spanIndex.spans.map(s=>({id:s.id,text:s.text})),claims}};
  rows.push(r);members.push(r.id);
 }
 groups.push({id,mechanism:kind==='role'?'role_reversal_mandatory_vs_optional':kind==='scope'?'explicit_none_with_generic_caution_vs_real_obligation':'uncertain_or_conflicting_source_boundary',typedRequestDigest:typed,members,status:'FRESH_SAME_FAMILY_EVAL_CANDIDATE_UNSEALED'});
}
assert.equal(rows.length,48);assert.equal(groups.length,12);
fs.mkdirSync(out,{recursive:true});const files={};for(const [n,o] of Object.entries({'evaluation-visible-panel.json':{schema:'dh-r55-adapt05-fresh-eval-source/v1',rows,fitAuthorized:false},'evaluation-lineage.json':{groups,fitAuthorized:false}})){const b=Buffer.from(JSON.stringify(o,null,2)+'\n');fs.writeFileSync(path.join(out,n),b);files[n]={sha256:sha(b),bytes:b.length}}
const r={schema:'dh-r55-adapt05-fresh-eval-receipt/v1',status:'SOURCE_ONLY_FRESH_EVAL_CANDIDATES_UNSEALED',groups:12,expressions:48,claims:480,positions:rows.reduce((n,r)=>n+r.spanIndex.spans.length*r.modelInput.claims.length,0),exactAndNumericMaskCollisionWithScannedSources:0,typedCollisionWithScannedSources:0,files,fitAuthorized:false,limits:'Fresh implementer-authored wording after train-only technical fit, before any new evaluation inference or reference labels. Role/scope same parent mechanisms; uncertainty/conflict boundary is a separate diagnostic stratum, no fabricated U labels. Collision check covers scanned auxiliary catalog sources plus scored ADAPT04 evaluation, not formal cross-split proof.'};
fs.writeFileSync(path.join(out,'evaluation-receipt.json'),JSON.stringify(r,null,2)+'\n');console.log(JSON.stringify(r));
