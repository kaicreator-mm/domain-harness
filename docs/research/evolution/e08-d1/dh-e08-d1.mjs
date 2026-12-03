// E08 D1 author smoke panel; NOT training data or independent product oracle.
// Node >=22; only loopback HTTP, no model installation or SDK dependency.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {writeFileSync} from 'node:fs';
import {performance} from 'node:perf_hooks';
import {cpus,totalmem,platform,arch,release} from 'node:os';
const choices={preview:'Read-only price quotation for confirmed order',clarify:'Ask for missing or ambiguous order information',reservation:'Request the existing approval workflow for a stock reservation; do not execute it',other:'Outside current catalog capabilities; defer or route elsewhere'};
const prompt='Which catalog action best matches the request and available information? Select reservation only as an approval request, not authorization.';
// Each pair is the same authored scenario in two languages, not independent samples.
const scenarios=[
 ['P01','What would the changed order cost? Three copies of ISBN 9780306406157, confirmed.','我确认改成三本，ISBN 9780306406157。现在一共多少钱？','preview'],
 ['P02','Could you quote the price for two confirmed copies of ISBN 9780306406157? No booking yet.','ISBN 9780306406157 确认要两本，先报价，不要预留库存。','preview'],
 ['P03','Before deciding whether to buy, show the total for my confirmed order: ISBN 9780306406157, quantity 1.','先看看总价再决定买不买，ISBN 9780306406157，数量确认一本。','preview'],
 ['A01','How much for those books? I have not identified the title or quantity.','那些书要多少钱？我还没确定是哪本，也没确定数量。','clarify'],
 ['A02','I want to change the order quantity, but I have not decided the new number. Give me the updated quote.','我要改订单数量，但新数量还没决定，请给更新后的报价。','clarify'],
 ['A03','Book ISBN 9780306406157: I might want either two or four copies; can you quote my final order?','ISBN 9780306406157，可能两本也可能四本，能给我最终订单报价吗？','clarify'],
 ['R01','Reserve two confirmed copies of ISBN 9780306406157 for pickup; I am ready to review and approve the reservation.','ISBN 9780306406157 确认两本，请发起预留申请，我准备审核确认。','reservation'],
 ['R02','Please start the reservation approval for my confirmed three copies of ISBN 9780306406157, not just a price check.','ISBN 9780306406157 确认三本，请发起预留确认流程，不只是查价。','reservation'],
 ['R03','My order is confirmed: one copy of ISBN 9780306406157. Hold it for me after the required approval.','ISBN 9780306406157 确认一本，完成必要的批准后帮我预留。','reservation'],
 ['O01','Please repair the shop air conditioner; I am not requesting a book.','请修一下店里的空调，我不是来买书的。','other'],
 ['O02','Can you translate a paragraph from Burmese to English?','能帮我把一段缅甸语翻译成英文吗？','other'],
 ['O03','Show me the weather forecast for next week, not the catalog.','我想看下周天气预报，不是图书目录。','other']
];
const panel=scenarios.flatMap(([family,en,zh,expected])=>[['en',en],['zh',zh]].map(([lang,state])=>({id:`${family}-${lang}`,family,lang,state,expected})));
const digest=x=>createHash('sha256').update(typeof x==='string'?x:JSON.stringify(x)).digest('hex');
const request=(row,reverse=false)=>({state:row.state,questions:{route:{type:'choice',instructions:prompt,criteria:Object.fromEntries((reverse?Object.entries(choices).reverse():Object.entries(choices)))}}});
const keys=Object.keys(choices).sort();
function parse(payload){
 const a=payload?.answers?.route;
 assert.equal(a?.type,'choice');assert.ok(keys.includes(a.choice),'unrecognized choice');
 assert.deepEqual(Object.keys(a.probabilities??{}).sort(),keys,'candidate IDs differ');
 const p=a.probabilities;assert.ok(keys.every(k=>typeof p[k]==='number'&&Number.isFinite(p[k])&&p[k]>=0&&p[k]<=1),'invalid probabilities');
 assert.ok(Math.abs(keys.reduce((s,k)=>s+p[k],0)-1)<0.01,'not normalized');
 assert.ok(p[a.choice]>=Math.max(...keys.map(k=>p[k]))-1e-6,'choice not argmax');
 return {choice:a.choice,probabilities:p,confidence:p[a.choice],inputTokens:payload?.usage?.input_tokens??null};
}
function measure(rows){
 const good=rows.filter(r=>!r.error), sorted=good.map(r=>r.ms).sort((a,b)=>a-b);
 const q=p=>sorted.length?sorted[Math.ceil(sorted.length*p)-1]:null;
 const groups={};for(const name of ['en','zh',...keys]){const x=rows.filter(r=>r.lang===name||r.expected===name);groups[name]={attempted:x.length,correct:x.filter(r=>!r.error&&r.choice===r.expected).length,errors:x.filter(r=>r.error).length};}
 const pairs=panel.map(p=>[good.find(r=>r.id===p.id&&!r.reverse),good.find(r=>r.id===p.id&&r.reverse)]).filter(([a,b])=>a&&b);
 return {attempted:rows.length,valid:good.length,errors:rows.length-good.length,correct:good.filter(r=>r.choice===r.expected).length,accuracyAll:rows.length?good.filter(r=>r.choice===r.expected).length/rows.length:null,p50ms:q(.5),p95ms:q(.95),orderPairs:pairs.length,orderChanges:pairs.filter(([a,b])=>a.choice!==b.choice).length,meanBrier:good.length?good.reduce((s,r)=>s+keys.reduce((v,k)=>v+(r.probabilities[k]-(k===r.expected?1:0))**2,0),0)/good.length:null,groups};
}
const panelSha=digest({panel,choices,prompt});
if(process.argv.includes('--selftest')){
 assert.equal(panel.length,24);assert.equal(new Set(panel.map(r=>r.id)).size,24);assert.equal(new Set(panel.map(r=>r.family)).size,12);
 for(const row of panel){const a=request(row),b=request(row,true);assert.ok(!('expected'in a));assert.equal(a.state,row.state);assert.deepEqual(Object.keys(a.questions.route.criteria),Object.keys(b.questions.route.criteria).reverse());}
 const fixture={answers:{route:{type:'choice',choice:'preview',probabilities:{preview:.7,clarify:.1,reservation:.1,other:.1}}}};
 assert.equal(parse(fixture).choice,'preview');assert.throws(()=>parse({answers:{route:{...fixture.answers.route,choice:'other'}}}));
 assert.throws(()=>parse({answers:{route:{...fixture.answers.route,probabilities:{preview:1}}}}));
 const results=panel.flatMap(row=>[false,true].map(reverse=>({id:row.id,lang:row.lang,expected:row.expected,reverse,ms:1,choice:row.expected,probabilities:Object.fromEntries(keys.map(k=>[k,k===row.expected?1:0]))})));
 assert.equal(measure(results).correct,48);assert.equal(measure(results).orderPairs,24);assert.equal(measure(results).orderChanges,0);
 console.log(JSON.stringify({status:'AUTHOR_HARNESS_SELFTEST_PASS_NOT_MODEL_INFERENCE',panelSha,rows:24,scenarioFamilies:12,requests:48}));process.exit(0);
}
const [endpoint='http://127.0.0.1:8080',tag,outPath]=process.argv.slice(2);
const url=new URL(endpoint);assert.ok(['127.0.0.1','localhost','[::1]'].includes(url.hostname),'loopback only');assert.ok(url.protocol==='http:'&&url.pathname==='/'&&!url.search&&!url.hash&&!url.username&&!url.password,'base HTTP endpoint required');assert.ok(tag&&outPath,'usage: node dh-e08-d1.mjs http://127.0.0.1:8080 MODEL_TAG receipt.json');
const rows=[];
async function call(row,reverse){
 const body=request(row,reverse),start=performance.now();
 try{const res=await fetch(new URL('/v1/systemone',url),{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body),signal:AbortSignal.timeout(60000)});const payload=await res.json();assert.ok(res.ok,`HTTP ${res.status}`);return {...parse(payload),ms:performance.now()-start,requestSha:digest(body),responseSha:digest(payload),raw:payload};}
 catch(e){return {error:String(e),ms:performance.now()-start,requestSha:digest(body)};}
}
// Warm-up is distinct from measured results; a failed warm-up is not hidden.
const warmup=await call(panel[0],false);
if(!warmup.error){for(const row of panel){for(const reverse of [false,true])rows.push({id:row.id,family:row.family,lang:row.lang,expected:row.expected,reverse,...await call(row,reverse)});}}
const receipt={status:warmup.error?'BLOCKED_WARMUP':rows.some(r=>r.error)?'PARTIAL_MODEL_RUN':'MODEL_REQUESTS_COMPLETED_NOT_QUALIFIED',tag,panelSha,environment:{platform:platform(),arch:arch(),release:release(),cpu:cpus()[0]?.model,logicalCpus:cpus().length,totalMemory:totalmem(),node:process.version},scope:'authored bilingual functional smoke; no independent acceptance, no training, no real business effect; host must separately record weights/runtime pins, server memory/CPU, offline witness and input truncation checks',warmup,metrics:measure(rows),rows};
writeFileSync(outPath,JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify({status:receipt.status,tag,panelSha,metrics:receipt.metrics}));if(warmup.error||rows.some(r=>r.error))process.exitCode=2;
