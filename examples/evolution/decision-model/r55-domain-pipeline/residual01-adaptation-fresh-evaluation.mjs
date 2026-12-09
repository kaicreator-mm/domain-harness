// Fresh within-family evaluation candidates; source-only, no reference labels and no fit.
import fs from 'node:fs';import path from 'node:path';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {digest,validateTask} from '../r52-dm2-compact/compact.mjs';import {indexQuestion} from '../r55-catalog/visible-span-index.mjs';
const [trainRoot,oldRoot,aRoot,targetRoot,out]=process.argv.slice(2),read=p=>JSON.parse(fs.readFileSync(p)),sha=b=>createHash('sha256').update(b).digest('hex'),raw=n=>fs.readFileSync(new URL(n,import.meta.url));
const train=read(path.join(trainRoot,'visible-review-panel.json'));assert.equal(sha(fs.readFileSync(path.join(trainRoot,'visible-review-panel.json'))),'43919fa7da2e90cf9ded8dbf303e1336ff19000f74fffb5cea5301508ac27077');
const norm=s=>s.normalize('NFKC').trim().toLowerCase(),mask=s=>norm(s).replace(/\d+(?:\.\d+)?/g,'<n>').replace(/\s+/g,' ');
const qs=new Set(),ts=new Set(),templates=new Set();function remember(t){if(!t.requests)return;qs.add(norm(t.question));templates.add(mask(t.question));ts.add(digest(t.requests))}
for(const w of ['wave-01','wave-02']){for(const r of read(path.join(oldRoot,w,'visible-inputs.json')).visibleFamilies)remember(r.task);for(const r of read(path.join(aRoot,w,'visible-inputs.json')).visibleExpressions)remember(r.task)}
for(const r of read(path.join(targetRoot,'visible-inputs.json')))remember(r.task);
for(const r of train.rows)remember(r.modelInput.task);
const anchor=train.rows[0].modelInput.task,claims=train.rows[0].modelInput.claims;
assert.equal(claims.length,10);
const role=[
 [a=>`The review packet separates essential stock from dispensable stock. Only preview ${a} belongs to the essential portion.`,a=>`审查材料将不可缺少的藏书与可舍弃的藏书分开。只有预览 ${a} 属于不可缺少的部分。`],
 [a=>`A reduced budget may force removal of one preview. Keep preview ${a} even under that reduction.`,a=>`预算缩减时可能不得不舍弃一项预览。即使预算缩减，也必须保留预览 ${a}。`],
 [a=>`The committee will accept the feasibility review with the other item removed, but not with preview ${a} removed.`,a=>`委员会允许另一项目从可行性审查中移除，但不能移除预览 ${a}。`],
 [a=>`Preview ${a} is a condition of the review, not merely a preference. The other preview is discretionary.`,a=>`预览 ${a} 是审查的必要条件，而不只是偏好。另一项预览可酌情舍弃。`],
 [a=>`This cycle has one nonnegotiable item: preview ${a}. The other item can be left out if needed.`,a=>`本周期只有一项不可妥协的要求：预览 ${a}。必要时另一项可以省略。`],
 [a=>`The prior note listed both previews as equally optional. The current instruction makes preview ${a} indispensable.`,a=>`旧记录把两项预览都列为可选。当前指令明确要求预览 ${a} 不可缺少。`]
];
const scope=[
 [b=>b?`For this review, moving unused allowance between the two previews is forbidden.`:`For this review, there is no additional obligation and no ban on moving unused allowance between the previews.`,b=>b?'本次审查禁止在两项预览之间转移未使用的预算。':'本次审查没有额外义务，也没有禁止两项预览之间转移未使用预算的规定。'],
 [b=>b?'The two allowances must not subsidize one another.':'The ordinary terms apply; there is explicitly no additional obligation or cross-subsidy restriction.',b=>b?'两笔预算不得互相补贴。':'适用普通条款，明确不存在额外义务或交叉补贴限制。'],
 [b=>b?'A surplus on either preview cannot be used to cover the other preview.':'No extra obligation applies, including no restriction against using a surplus to cover the other preview.',b=>b?'任一预览的结余不能用于弥补另一预览。':'没有额外义务，包括没有禁止使用结余弥补另一预览的限制。'],
 [b=>b?'The written terms explicitly bar pooling the two allowances.':'The written terms explicitly impose no added obligation or prohibition on pooling.',b=>b?'书面条款明确禁止合并两笔预算。':'书面条款明确没有附加义务，也没有禁止合并预算。'],
 [b=>b?'The former rules are not the issue; the current review explicitly forbids transferring funds between A and B.':'The former restrictions are not in force; the current review explicitly has no extra obligation or transfer ban.',b=>b?'旧规则并非本次依据；当前审查明确禁止 A 与 B 之间调拨资金。':'旧限制不再生效；当前审查明确无额外义务，也无调拨禁令。'],
 [b=>b?'Keep any unused allowance tied to its own preview: cross-funding is prohibited.':'No special obligation or cross-funding prohibition is attached to this read-only review.',b=>b?'任何结余预算均须留在各自预览中，禁止跨项补贴。':'本次只读审查不附带特殊义务或跨项补贴禁令。']
];
const rows=[],groups=[];for(const [kind,patterns] of [['role',role],['scope',scope]])for(const [i,pair] of patterns.entries()){
 const k=groups.length,task=structuredClone(anchor);task.requests[0].request.quantity=2+(k%7);task.requests[1].request.quantity=9+(k%9);task.requests[0].request.budgetCents=5050+50*k;task.requests[1].request.budgetCents=8650+50*k;
 while(ts.has(digest(task.requests)))task.requests[1].request.budgetCents+=50;
 const typed=digest(task.requests);ts.add(typed);const id='adapt04-eval-'+String(k+1).padStart(2,'0'),members=[];
 for(const [arm,val] of (kind==='role'?['A','B']:[false,true]).entries())for(const [li,lang] of ['en','zh'].entries()){
  const t=structuredClone(task);t.language=lang;
  const opening=lang==='en'?'Assess read-only feasibility of previews A and B for the review file.':'请为审查档案评估预览 A 和 B 的只读可行性。';
  const closing=lang==='en'?'Return the checked information only, without executing a purchase.':'仅返回核查信息，不执行采购。';
  t.question=[opening,pair[li](val),closing].join(lang==='en'?' ':'');validateTask(t);
  assert(!qs.has(norm(t.question)));assert(!templates.has(mask(t.question)));qs.add(norm(t.question));templates.add(mask(t.question));
  const spanIndex=indexQuestion(t.question),r={id:id+'-'+arm+'-'+lang,taskDigest:digest(t),spanIndex,modelInput:{domain:'catalog',task:t,spans:spanIndex.spans.map(s=>({id:s.id,text:s.text})),claims}};
  rows.push(r);members.push(r.id);
 }
 groups.push({id,mechanism:kind==='role'?'role_reversal_mandatory_vs_optional':'explicit_none_with_generic_caution_vs_real_obligation',typedRequestDigest:typed,members,status:'FRESH_SAME_FAMILY_EVAL_CANDIDATE_UNSEALED'});
}
assert.equal(rows.length,48);assert.equal(groups.length,12);
fs.mkdirSync(out,{recursive:true});const files={};for(const [n,o] of Object.entries({'evaluation-visible-panel.json':{schema:'dh-r55-adapt04-fresh-eval-source/v1',rows,fitAuthorized:false},'evaluation-lineage.json':{groups,fitAuthorized:false}})){const b=Buffer.from(JSON.stringify(o,null,2)+'\n');fs.writeFileSync(path.join(out,n),b);files[n]={sha256:sha(b),bytes:b.length}}
const r={schema:'dh-r55-adapt04-fresh-eval-receipt/v1',status:'SOURCE_ONLY_FRESH_EVAL_CANDIDATES_UNSEALED',groups:12,expressions:48,claims:480,positions:rows.reduce((n,r)=>n+r.spanIndex.spans.length*r.modelInput.claims.length,0),exactAndNumericMaskCollisionWithScannedSources:0,typedCollisionWithScannedSources:0,files,fitAuthorized:false,limits:'Fresh wording authored by implementer, independent semantic label review required. Same parent mechanisms by design; comparison covers scanned auxiliary catalog sources only, not formal cross-split or generalization proof.'};
fs.writeFileSync(path.join(out,'evaluation-receipt.json'),JSON.stringify(r,null,2)+'\n');console.log(JSON.stringify(r));
