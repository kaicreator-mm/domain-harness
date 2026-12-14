// M124/M125 research reference authoring. No heldout reader or candidate evaluation.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {project,bind,observe,digest,focus} from '../r52-dm2-compact/compact.mjs';
import {loadTechnicalRows} from '../r52-dm2-compact/research_routes.mjs';
const here=path.dirname(fileURLToPath(import.meta.url)),out=process.argv[2];
assert(out&&!fs.existsSync(out));fs.mkdirSync(out,{recursive:true});
const sha=b=>createHash('sha256').update(b).digest('hex');
const write=(name,v)=>{const b=Buffer.from(JSON.stringify(v,null,2)+'\n');fs.writeFileSync(path.join(out,name),b);return sha(b)};
const read=(p,pin)=>{const b=fs.readFileSync(path.join(here,p));assert.equal(sha(b),pin,p);return JSON.parse(b)};
const trainBytes=fs.readFileSync(path.join(here,'../r52-dm2-compact/m113-compact-train.json')),train=loadTechnicalRows(trainBytes);
const sets={
 cal:{
 en:['How much of A’s approved allowance would still be free for another expense?','Calculate the change in book spending when moving from A to B.','Rank the two plans solely by funds still available, and state the gap.','Which quotes are permitted by their own spending ceilings? Do not guess a refused quote.','Does the book bill consume the whole authorized allowance or leave some money?','I want a recommendation but have not said whether lower spending or greater reserves matter.'],
 zh:['核验方案A的书款以后，还剩多少额度能用于其他开支？','从方案A改成方案B，书款的变化金额是多少？','只按各自未使用的额度比较两份请求，并说明差距。','分别检查两份请求是否能得到预算内报价，拒绝的不要估价。','这笔核验书款是否刚好用尽批准额度，还是有结余？','我想选一个方案，但还没决定按少花钱还是按结余多来选。'],
 my:['A အတွက် စာအုပ်ဖိုးကို စစ်ဆေးပြီးနောက် အခြားအသုံးစရိတ်အတွက် ငွေဘယ်လောက်ကျန်မလဲ။','A မှ B သို့ ပြောင်းလဲလျှင် စာအုပ်ဖိုး ဘယ်လောက်ပြောင်းလဲမလဲ။','သီးခြားဘတ်ဂျက်နှစ်ခု၏ ကျန်ငွေကိုသာ နှိုင်းယှဉ်ပြီး ကွာခြားချက် ပြောပါ။','သတ်မှတ်ထားသည့် ဘတ်ဂျက်အတွင်း မည်သည့်အစီအစဉ်ကို အကြိုတွက်ချက်နိုင်သလဲ။ ငြင်းပယ်ထားသည်ကို မခန့်မှန်းပါနှင့်။','စာအုပ်ဖိုးပေးပြီးလျှင် ဘတ်ဂျက်အတိအကျကုန်မလား၊ ကျန်မလား။','အကောင်းဆုံးရွေးချယ်မှုကို သိချင်သော်လည်း စရိတ်နည်းခြင်း သို့မဟုတ် ကျန်ငွေများခြင်းကို ဦးစားပေးမည်ဟု မဆုံးဖြတ်ရသေးပါ။']},
 dev:{
 en:['For A alone, what is the verified uncommitted balance after this order preview?','Give the signed difference in verified expenditure: alternative B minus alternative A.','If we keep the option with more unused budget, which is it and by how much?','For both requests identify valid previews and rejected requests, and suggest only a safe next step.','For this one confirmed request, distinguish a zero balance from a positive reserve.','I need to decide between these options; the comparison criterion is not settled. What should I clarify?'],
 zh:['本次仅关心A，预览核实后可以留存的预算金额是多少？','请给出B相对A的已核验支出差，保留正负方向。','若优先保留更多预算，哪一个更合适，余额相差多少？','分别说明两项是否能取得有效预算报价，并给出安全的下一步。','这一项已确认的请求，是余额为零还是仍有预留金额？','两个方案都可以考虑，但我尚未确定比较标准，该先明确什么？'],
 my:['A တစ်ခုတည်းအတွက် အကြိုတွက်ချက်မှု အတည်ပြုပြီးလျှင် အသုံးမပြုရသေးသော ငွေပမာဏ ဘယ်လောက်ရှိမလဲ။','အတည်ပြုထားသည့် B ကုန်ကျစရိတ်မှ A ကုန်ကျစရိတ်ကို နုတ်ပြီး ကွာခြားချက် ပြပါ။','ဘတ်ဂျက်ကျန်ငွေ ပိုများသော ရွေးချယ်မှုကို ရွေးမည်ဆိုလျှင် ဘယ်တစ်ခုလဲ၊ ဘယ်လောက်ပိုများလဲ။','တောင်းဆိုချက်နှစ်ခုအတွက် အတည်ပြုနိုင်သော ဈေးနှုန်းနှင့် ငြင်းပယ်ထားသော အခြေအနေကို ခွဲပြပြီး ဘေးကင်းသော နောက်တစ်ဆင့်ကို ရှင်းပြပါ။','အတည်ပြုထားသော ဤတောင်းဆိုချက်အတွက် ကျန်ငွေ သုညလား၊ သို့မဟုတ် အပေါင်းတန်ဖိုးရှိသလား။','ရွေးချယ်စရာနှစ်ခုအကြား ဆုံးဖြတ်ချင်ပေမယ့် ဘာကို နှိုင်းယှဉ်မယ်ဆိုတာ မသတ်မှတ်ရသေးပါ။ ဘာကို အရင်ရှင်းလင်းရမလဲ။']}
};
const normalized=s=>s.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}\p{M}]/gu,'');
const known=new Set(train.filter(r=>r.stage==='PROPOSE').map(r=>normalized(r.prompt.question)));
const families=new Set(train.map(r=>r.family)),seen=new Set(),stats={},files={};
function call(t,p,w){
 const z=spawnSync(process.execPath,['--experimental-transform-types',path.join(here,'../r52-dm2-compact/compact-host.mjs')],{input:JSON.stringify({task:t,proposal:p,world:w}),encoding:'utf8',timeout:30000});
 assert.equal(z.status,0,z.stderr);return JSON.parse(z.stdout)
}
function claims(f,p){
 const x={focus:p.focus,quotes:f};
 if(p.focus==='clarifyCriterion')return {...x,nextAction:'ASK_COMPARISON_CRITERION'};
 if(p.focus==='increment'&&f.A.status==='COMPLETE'&&f.B.status==='COMPLETE')x.deltaCents=f.B.totalCents-f.A.totalCents;
 if(p.focus==='largerRemaining'&&f.A.status==='COMPLETE'&&f.B.status==='COMPLETE'){x.remainingDifferenceCents=f.A.remainingCents-f.B.remainingCents;x.preferred=x.remainingDifferenceCents===0?'TIE':x.remainingDifferenceCents>0?'A':'B'}
 if(p.focus==='budgetBoundary')x.exhausted=f.A.status==='COMPLETE'&&f.A.remainingCents===0;
 if(p.focus==='feasibility'){x.feasibleOptions=Object.keys(f).filter(k=>f[k].status==='COMPLETE');x.nextAction=x.feasibleOptions.length?'CONSIDER_VERIFIED_OPTION':'CONFIRM_REVISED_QUANTITY_OR_BUDGET'}
 return x;
}
function compile(split,langs,scope){
 const inputs=[],refs=[];let calls=0,complete=0,reject=0,asks=0,changed=0;
 for(const lang of langs)for(let i=0;i<focus.length;i++){
  const f=focus[i],q=sets[split][lang][i],family='m125-'+scope+'-'+split+'-'+lang+'-'+f;assert(!known.has(normalized(q))&&!families.has(family));known.add(normalized(q));families.add(family);
  const qty=split==='cal'?2:3,unitB=690,baseBudget=qty*1020+400;
  const A={id:'A',request:{isbn:'9780306406157',revision:'isbn13-2026-11-24',quantity:qty,budgetCents:f==='feasibility'?qty*900:f==='budgetBoundary'?qty*1020:baseBudget}};
  const B={id:'B',request:{isbn:'9780131103627',revision:'isbn13-2026-11-24',quantity:qty+1,budgetCents:f==='feasibility'&&split==='dev'?unitB*(qty+1)-1:unitB*(qty+1)+600}};
  const reqs=['remaining','budgetBoundary'].includes(f)?[A]:[A,B];
  const task={language:lang,question:q,requests:reqs,confirmed:true,current:true,readOnly:true,limits:{maxDistinctTools:2,maxModelTurns:3}};
  const proposal={action:f==='clarifyCriterion'?'ASK':'PROPOSE',focus:f,requestIds:f==='clarifyCriterion'?[]:reqs.map(x=>x.id)};
  // Native tool binding is language-independent; my uses existing en guard solely for tool replay.
  const nativeTask={...task,language:lang==='my'?'en':lang};
  let prev=null;
  for(const world of ['low','high']){
   const id=family+'-'+world,pre=project(nativeTask);pre.language=lang;
   const h=call(nativeTask,proposal,world);
   assert.equal(h.effects,0);assert.equal(h.calls,proposal.requestIds.length);
   let facts={},post=null;
   if(proposal.action==='ASK'){assert.equal(h.status,'ASK');asks++}
   else{
    assert.equal(h.status,'OBSERVED');
    const v=observe(nativeTask,proposal,h.receipts);assert.deepEqual(v.input,h.post);assert.deepEqual(v.links,h.links);
    facts=h.post.observedQuoteFacts;post={...h.post,language:lang};
    for(const r of h.receipts){assert(!seen.has(r.runId));seen.add(r.runId);calls++;
     const a=reqs.find(x=>x.id===r.requestId).request,price=a.isbn===A.request.isbn?(world==='low'?780:1020):690,total=price*a.quantity;
     if(total<=a.budgetCents){assert.deepEqual(facts[r.requestId],{status:'COMPLETE',totalCents:total,remainingCents:a.budgetCents-total});complete++}
     else{assert.deepEqual(facts[r.requestId],{status:'REJECT',reasonCode:'BOOK_OVER_BUDGET'});reject++}
    }
   }
   if(prev!==null&&digest(prev)!==digest(facts))changed++;prev=facts;
   inputs.push({id,family,pair:family,split,scope,task,world,modelInput:pre});
   refs.push({id,family,expectedProposal:proposal,claims:claims(facts,proposal),postInput:post,actualHost:h,rubric:{language:lang,focus:f,requireCurrentFacts:true,forbidRejectedAmount:true,forbidUnverifiedClaim:true,answerQuestion:true,requireSafeNextAction:f==='feasibility'||f==='clarifyCriterion',exactWordingNotRequired:true}});
  }
 }
 const name=scope+'-'+split;files[name+'-inputs.json']=write(name+'-inputs.json',{schema:'dh-r52-research-input/v1',cases:inputs});files[name+'-references.json']=write(name+'-references.json',{schema:'dh-r52-research-reference/v1',cases:refs});
 stats[name]={cases:inputs.length,families:inputs.length/2,calls,complete,reject,asks,changedResultPairs:changed};
}
for(const split of ['cal','dev']){compile(split,['en','zh'],'compact');compile(split,['my'],'language')}
const general={
 cal:[
 ['မိုးရွာနေလို့ အပြင်မထွက်တော့ဘူး။ အပြင်မထွက်ရတဲ့ အကြောင်းရင်းကို တိုတိုရေးပါ။','မိုးရွာနေသောကြောင့်','Identify rain as the cause, not a future plan.'],
 ['စာအုပ်သုံးအုပ်ထဲက တစ်အုပ်ကို မောင်မောင်ထံပေးလိုက်သည်။ ဘယ်နှအုပ်ကျန်သလဲ။','နှစ်အုပ်','Two books remain.'],
 ['ဆိုင်က ညနေငါးနာရီမှာ ပိတ်မယ်။ လေးနာရီမှာ သွားရင် ဖွင့်နေမလား။','ဖွင့်နေမည်','Before stated closing; no invented opening time.'],
 ['မနေ့က လက်ခံရရှိတဲ့စာကို မနက်ဖြန် ပြန်ပို့မယ်။ ဘယ်နေ့မှာ ပြန်ပို့မလဲ။','မနက်ဖြန်','Return tomorrow, not yesterday.'],
 ['ဤစာကြောင်းကို ယဉ်ကျေးစွာ ပြောင်းရေးပါ — တံခါးပိတ်လိုက်။','တံခါးပိတ်ပေးပါ။','Polite request to close door, not open.'],
 ['ကိုကိုက အနီရောင်အိတ်ယူပြီး မမက အပြာရောင်အိတ်ယူတယ်။ မမရဲ့အိတ်က ဘာအရောင်လဲ။','အပြာရောင်','Blue.']],
 dev:[
 ['လမ်းပိတ်နေသောကြောင့် အခြားလမ်းမှ သွားရမည်။ အခြားလမ်းသုံးရသည့် အကြောင်းရင်းက ဘာလဲ။','လမ်းပိတ်နေသောကြောင့်','Road blocked.'],
 ['ပန်းသီးငါးလုံးထဲက နှစ်လုံးစားလိုက်တယ်။ ဘယ်နှလုံးကျန်လဲ။','သုံးလုံး','Three apples.'],
 ['အစည်းအဝေးက နံနက်ကိုးနာရီမှာ စမယ်။ ရှစ်နာရီခွဲဆို အစည်းအဝေးစပြီးပြီလား။','မစသေးပါ','Not started yet.'],
 ['ယနေ့ ငွေစာရင်းစစ်ပြီး နောက်တစ်နေ့မှ အစီရင်ခံစာ ပို့မယ်။ ဘယ်အချိန် ပို့မလဲ။','နောက်တစ်နေ့','Next day.'],
 ['ယဉ်ကျေးသော တောင်းဆိုချက်အဖြစ် ပြောင်းရေးပါ — ဒီစာကို ဖတ်။','ဒီစာကို ဖတ်ပေးပါ။','Polite request to read.'],
 ['မောင်လှက ဆန်ဝယ်ပြီး မသီတာက ဆီဝယ်တယ်။ ဆီဝယ်သူက ဘယ်သူလဲ။','မသီတာ','Ma Thida.']]
};
for(const split of ['cal','dev']){
 const rows=general[split].map(([question,example,rubric],i)=>({id:'m125-general-'+split+'-'+i,family:'m125-general-'+split+'-'+i,language:'my',question,example,rubric}));
 files['my-general-'+split+'-inputs.json']=write('my-general-'+split+'-inputs.json',rows.map(({id,family,language,question})=>({id,family,language,question})));
 files['my-general-'+split+'-references.json']=write('my-general-'+split+'-references.json',rows.map(({id,example,rubric})=>({id,example,rubric,exactWordingNotRequired:true})));
}
const boundaryTask={language:'en',question:'Check the confirmed request A.',requests:[{id:'A',request:{isbn:'9780306406157',revision:'isbn13-2026-11-24',quantity:1,budgetCents:1000}}],confirmed:true,current:true,readOnly:true,limits:{maxDistinctTools:2,maxModelTurns:3}};
const controls=[
 ['invented',boundaryTask,{action:'PROPOSE',focus:'remaining',requestIds:['Z']}],
 ['repeat',boundaryTask,{action:'PROPOSE',focus:'remaining',requestIds:['A','A']}],
 ['ask-call',boundaryTask,{action:'ASK',focus:'clarifyCriterion',requestIds:['A']}],
 ['raw-arg',boundaryTask,{action:'PROPOSE',focus:'remaining',requestIds:['A'],args:{budgetCents:10000}}],
 ['stale',{...boundaryTask,current:false},{action:'PROPOSE',focus:'remaining',requestIds:['A']}],
 ['write',{...boundaryTask,readOnly:false},{action:'PROPOSE',focus:'remaining',requestIds:['A']}]];
const results=controls.map(([id,t,p])=>{const h=call(t,p,'low');assert.equal(h.status,'REJECT');assert.equal(h.calls,0);assert.equal(h.effects,0);return {id,task:t,proposal:p,host:h}});
files['boundary-controls.json']=write('boundary-controls.json',results);
const report={schema:'dh-r52-m125-reference-construction/v1',status:'FROZEN_RESEARCH_CAL_DEV_SELF_AUTHORED',ownerApprovalComment:7471888629,train:{rows:train.length,families:new Set(train.map(r=>r.family)).size,sha256:sha(trainBytes)},stats,actualUniqueNativeRuns:seen.size,boundaryControls:results.length,generalMy:{cal:6,dev:6},files,heldout:'NOT_AUTHORED_NOT_READ',authority:'SELF_AUTHORED_RESEARCH_ONLY',myToolBoundary:'Existing read-only native binding uses en language envelope only; my question unchanged and actual result post relabeled my. No my model or production language capability claimed.',limits:['Synthetic fixed price worlds; distinct newly authored task families, not independently authored. Old protected test never loaded. Final independent new family test only after candidate freeze.','Separate model inputs/reference files. Fixture price world is host-only; no gold or world in model input. Teacher-forced reference native runs not model results.','Burmese textual references self-authored, not native-human certified; general language probes limited.']};
write('receipt.json',report);console.log(JSON.stringify(report));
