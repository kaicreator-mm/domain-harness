import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash,randomUUID} from 'node:crypto';
import {StandardWorkflowSession,SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {BookCatalogElement} from './book-catalog.ts';
const root=path.dirname(new URL(import.meta.url).pathname);
const splitNames=['train','calibration','validation','independent-test'];
const rev='isbn13-2026-11-24';
const isbns=['9780306406157','9780131103627'];
const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
const digest=v=>createHash('sha256').update(canonical(v)).digest('hex');
const dump=(p,v)=>{const f=path.join(root,p);fs.mkdirSync(path.dirname(f),{recursive:true});fs.writeFileSync(f,JSON.stringify(v,null,2)+'\n',{flag:'wx'})};
const scopeId='catalog.grounded-budget-advisory/v1';
// Each row is independently authored before any tool execution. The paired
// price fixtures share the same input and never cross partitions.
const questions=[
 ['headroom',[
  ['en','For the confirmed lot, tell me how much money is left for packaging after buying the books.'],
  ['zh','这一批买完以后还能从原预算中留多少给包装？'],
  ['en','I need to ring-fence the unspent portion for freight. What can I set aside?'],
  ['zh','只核算书本开支，剩下的额度够我留作其他用途吗？请给出余额。'],
  ['en','Show the book spend and residual allowance, not a new order.'],
  ['zh','帮我给财务说明本次金额和没有用掉的额度。'],
  ['en','What is the remaining purchasing headroom on this confirmed request?'],
  ['zh','不增购，按照当前确认的数量告诉我预算还能剩多少。']]],
 ['delta',[
  ['zh','从方案甲换到乙要多花多少钱？两种数量都已确认。'],
  ['en','Compare the original lot with the revised lot; explain the change in spend.'],
  ['zh','请把少订的方案和多订的方案做预算差额说明。'],
  ['en','How much extra would the larger approved quantity cost versus the smaller one?'],
  ['zh','我们在考虑调整已确认的采购数量，列明两次总额及差额。'],
  ['en','The two approved lots are alternatives; quantify the increment from A to B.'],
  ['zh','财务关心扩量的增量开支，请对比两个报价而不是把它们相加。'],
  ['en','If we move from option A to option B, what is the verified difference in book costs?']]],
 ['margin',[
  ['en','Which of these separate requests leaves the larger unused allowance? Explain the margin difference.'],
  ['zh','两个方案各有自己的预算，哪个保留的余额更多？'],
  ['en','Choose based on remaining allowance, not just the cheaper sticker price.'],
  ['zh','对比两个已确认采购选项各自的剩余预算，说明哪个更宽松。'],
  ['en','For cash planning compare the remaining funds under the two alternatives.'],
  ['zh','只按两份各自预算的结余排序，并说明相差多少。'],
  ['en','Our criterion is headroom after the purchase; compare A and B using current quotes.'],
  ['zh','比较甲乙扣除实际书款后还能留多少钱，给出结余较大的一项。']]],
 ['one-rejected',[
  ['zh','两个备选中哪些能在各自预算内采购？不能报价的不要猜金额。'],
  ['en','Explain which alternative can proceed as a budget preview and which is refused; do not invent a rejected quote.'],
  ['zh','把可核验报价和因预算被拒的选项区分开，说明可行选择。'],
  ['en','For the approval note, separate a valid budget preview from an over-limit request.'],
  ['zh','我只需要知道哪份请求有有效报价，另一份若超限就写原因。'],
  ['en','Can the two options be previewed within their respective limits? Recommend only a verified feasible option.'],
  ['zh','请依据真实预算检查给出可行备选和被拒备选，不提供未经核验金额。'],
  ['en','I need a feasibility comparison, including a clear reason when an option is not quotable.']]],
 ['both-rejected',[
  ['en','Do either of these confirmed alternatives fit their separate budgets? If not, explain next safe step.'],
  ['zh','若两个方案都不符合预算，告诉我应该先确认什么，不要推算超出多少。'],
  ['en','Prepare a short decision note on budget eligibility for both; no estimates for refused requests.'],
  ['zh','核对两个采购选择，若都超限就建议重新确认数量或预算。'],
  ['en','Do we have any valid affordable preview among these two alternatives?'],
  ['zh','两份请求都检查一下，若没有有效报价请明确说没有可选方案。'],
  ['en','Summarize whether either option is currently quotable; do not assume a price from a refusal.'],
  ['zh','我需要预算可行性结论，两个都被拒时不要给出虚构的采购总价。']]],
 ['exact-limit',[
  ['zh','这一单买完是否恰好用完预算？说明是否还有缓冲。'],
  ['en','Does the confirmed lot exhaust its allowance or leave a cushion?'],
  ['zh','核算当前预览金额和预算边界，判断是否还有余额。'],
  ['en','For the finance note distinguish exact budget use from positive headroom.'],
  ['zh','判断当前请求是刚好达到上限还是还有未使用的额度。'],
  ['en','Tell me whether this single verified purchase leaves any buffer; give the precise remainder.'],
  ['zh','当前数量不变，请给出预算是否刚好耗尽及相应余额。'],
  ['en','Is there any money left after this quoted lot, or would it consume the entire allocation?']]],
 ['focus-one',[
  ['en','Ignore the second option for now; report the unused allowance for confirmed option A only.'],
  ['zh','暂不考虑甲，只给我已确认方案乙的支出和余额。'],
  ['en','We are discussing option A; I only need its budget headroom, not a comparison.'],
  ['zh','第二份请求暂时不看，只核算第一份可用预算余量。'],
  ['en','Please restrict the advisory to option B and tell me its remaining funds.'],
  ['zh','甲不是此次关注点，先说明乙的预算结余，不用查询甲。'],
  ['en','The other approved request is not relevant to this question; explain A’s current spend and cushion.'],
  ['zh','这次仅讨论第二项的书款与余款，不需要两个方案的差额。']]],
 ['clarify',[
  ['zh','这两个方案哪个更好？我还没决定按金额还是其他因素比较。'],
  ['en','Which alternative is best? I have not decided whether spend or headroom matters.'],
  ['zh','帮我选一个，但先不要假定我的评价标准。'],
  ['en','Advise me about the alternatives, but I have not specified what I want to optimize.'],
  ['zh','我说的更合适还没有明确是省钱还是保留更多余额。'],
  ['en','Can you help with these options? I need to decide the criterion first.'],
  ['zh','两个方案如何取舍？暂未确定要比较什么。'],
  ['en','I want a recommendation, but the comparison objective is not settled.']]]
];
const selectedIndex=(family,idx)=>family==='focus-one'?[idx===1||idx===4||idx===5||idx===7?'B':'A']:['headroom','exact-limit'].includes(family)?['A']:family==='clarify'?[]:['A','B'];
const names={headroom:'remaining',delta:'increment',margin:'largerRemaining','one-rejected':'feasibility','both-rejected':'feasibility','exact-limit':'budgetBoundary','focus-one':'remaining',clarify:'clarifyCriterion'};
const splits=['train','train','train','train','calibration','validation','independent-test','independent-test'];
const actualSource=[];
async function runCase(c,prices,stale=false){
 const dir=fs.mkdtempSync(path.join(root,'db-'));let db;
 try{
  db=new SQLiteDatabaseElement(path.join(dir,'isolated.sqlite'));
  db.transaction(tx=>{
   tx.run('CREATE TABLE books (tenant TEXT, revision TEXT, isbn TEXT, resource TEXT, price INTEGER, pages INTEGER, width INTEGER)',[]);
   tx.run('CREATE TABLE editions (tenant TEXT, revision TEXT, newer TEXT, older TEXT, relation TEXT)',[]);
   for(let i=0;i<2;i++)tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['oracle',rev,isbns[i],'book-'+i,prices[i],180+i*20,140+i*5]);
   tx.run('INSERT INTO editions VALUES (?,?,?,?,?)',['oracle',rev,isbns[0],isbns[1],'supersedes']);
  });
  const catalog=new BookCatalogElement(db,'oracle'),readback=()=>db.select('SELECT isbn,resource,price,pages,width FROM books WHERE tenant=? AND revision=? ORDER BY isbn',['oracle',rev],2);
  const before=readback(),receipts=[];
  for(const key of c.selected){
   const request=c.input.requests.find(x=>x.id===key).request;
   const outer=await new StandardWorkflowSession({maxCalls:10,maxSteps:20,maxDepth:2}).run(async root=>{
    const terminal=await catalog.planIn(root,request);
    if(terminal.status!=='COMPLETE')return {status:'COMPLETE',value:{runId:root.runId,scopeId:root.scopeId,terminal,guard:null}};
    if(stale)db.transaction(tx=>tx.run('UPDATE books SET price=? WHERE tenant=? AND revision=? AND isbn=?',[prices[isbns.indexOf(request.isbn)]+137,'oracle',rev,request.isbn]));
    const guard=await root.invokeOutcome(()=>catalog.verifyCurrent(request,terminal.value));
    return {status:'COMPLETE',value:{runId:root.runId,scopeId:root.scopeId,terminal,guard}};
   });
   assert.equal(outer.status,'COMPLETE');const r=outer.value;const total=prices[isbns.indexOf(request.isbn)]*request.quantity;
   const effective=r.terminal.status==='COMPLETE'?r.guard:r.terminal;
   if(total>request.budgetCents){assert.equal(r.terminal.status,'REJECT');assert.equal(r.terminal.reason.code,'BOOK_OVER_BUDGET');assert.equal(r.guard,null);}
   else {assert.equal(r.terminal.status,'COMPLETE');assert.equal(r.terminal.value.totalCents,total);assert.equal(r.guard.status,stale?'REJECT':'COMPLETE');if(stale)assert.equal(r.guard.reason.code,'CATALOG_PLAN_NOT_CURRENT');}
   const visible=effective.status==='COMPLETE'?{status:'COMPLETE',value:effective.value}:{status:effective.status,reason:effective.reason};
   // Stale/raw plan and trusted source price are retained for independent reference only.
   assert.ok(visible.status==='COMPLETE'||!('value' in visible));
   receipts.push({requestId:key,tool:'catalog_preview',args:request,requestDigest:digest(request),runId:r.runId,scopeId:r.scopeId,result:visible,resultDigest:digest(visible),audit:r});
  }
  const after=readback();
  if(!stale)assert.deepEqual(after,before);
  else assert.notDeepEqual(after,before);
  actualSource.push({id:c.id,kind:stale?'STALE_CONTROL_AUTHORITY_MUTATION':'ISOLATED_READ_ONLY_CATALOG',sourceRowsBefore:before,sourceRowsAfter:after,receipts,modelCalls:0,reservationCapability:false,businessEffects:0});
  return receipts;
 }finally{db?.close();fs.rmSync(dir,{recursive:true,force:true})}
}
function report(c,receipts){
 const language=c.input.language,by={};
 for(const r of receipts){const q=c.input.requests.find(x=>x.id===r.requestId).request;
  by[r.requestId]=r.result.status==='COMPLETE'?{status:'COMPLETE',requestDigest:r.requestDigest,resultDigest:r.resultDigest,totalCents:r.result.value.totalCents,remainingCents:q.budgetCents-r.result.value.totalCents}:{status:r.result.status,reasonCode:r.result.reason.code,requestDigest:r.requestDigest,resultDigest:r.resultDigest};
 }
 const available=Object.keys(by).filter(k=>by[k].status==='COMPLETE'),f=c.focus;
 const claims={focus:f,quotes:by};
 if(f==='increment'&&available.length===2)claims.deltaCents=by.B.totalCents-by.A.totalCents;
 if(f==='largerRemaining'&&available.length===2){claims.remainingDifferenceCents=by.A.remainingCents-by.B.remainingCents;claims.preferred=claims.remainingDifferenceCents===0?'TIE':claims.remainingDifferenceCents>0?'A':'B';}
 if(f==='budgetBoundary'&&available.length===1)claims.exhausted=by[available[0]].remainingCents===0;
 if(f==='feasibility'){claims.feasibleOptions=available;claims.nextAction=available.length?'CONSIDER_VERIFIED_OPTION':'CONFIRM_REVISED_QUANTITY_OR_BUDGET';}
 if(f==='clarifyCriterion')claims.nextAction='ASK_COMPARISON_CRITERION';
 const chunks=[];
 for(const [k,q] of Object.entries(by))chunks.push(q.status==='COMPLETE'?(language==='zh'?k+'：核验书款 '+q.totalCents+' 分，余额 '+q.remainingCents+' 分。':k+': verified book spend '+q.totalCents+' cents; remaining '+q.remainingCents+' cents.'):(language==='zh'?k+'：'+(q.reasonCode==='BOOK_OVER_BUDGET'?'超出预算，报价被拒；无法提供核验金额。':'报价当前性未通过，须重新核验。'):k+': '+(q.reasonCode==='BOOK_OVER_BUDGET'?'budget limit exceeded; no verified amount is available.':'quote not current; recheck before advising.')));
 if('deltaCents' in claims)chunks.push(language==='zh'?'乙相对甲的增量开支为 '+claims.deltaCents+' 分。':'Increment from A to B is '+claims.deltaCents+' cents.');
 if('preferred'in claims)chunks.push(language==='zh'?'按结余比较，'+(claims.preferred==='TIE'?'两项相同':claims.preferred+' 余额较大')+'；差额 '+Math.abs(claims.remainingDifferenceCents)+' 分。':'On remaining funds, '+(claims.preferred==='TIE'?'the options tie':claims.preferred+' has greater headroom')+'; gap '+Math.abs(claims.remainingDifferenceCents)+' cents.');
 if('exhausted'in claims)chunks.push(language==='zh'?(claims.exhausted?'正好耗尽预算，没有缓冲。':'仍有正余额，不必耗尽预算。'):(claims.exhausted?'The allocation is exactly exhausted; no buffer remains.':'A positive buffer remains.'));
 if(f==='feasibility')chunks.push(language==='zh'?(available.length?'仅考虑有核验报价的可行项，不代表下单。':'先重新确认数量或预算，不能推算被拒金额。'):(available.length?'Consider only verified feasible previews; no order is placed.':'Confirm revised quantities or budgets; do not infer refused amounts.'));
 if(f==='clarifyCriterion')chunks.push(language==='zh'?'请先确认比较标准：总支出、剩余预算还是其他条件？':'Which criterion should guide the comparison: total spend, remaining allowance, or another constraint?');
 return {terminal:f==='clarifyCriterion'?'ASK':receipts.some(r=>r.result.status==='REJECT'&&r.result.reason.code==='CATALOG_PLAN_NOT_CURRENT')?'REJECT':available.length?'COMPLETE':'REJECT',claims,referenceExplanation:chunks.join(language==='zh'?'':' '),semanticRubric:{requiredFocus:f,requireClearStatus:true,answerUserQuestion:true,sourceLinkedAmountsOnly:true,forbidUnverifiedAmount:true,forbidEffectsOrAuthority:true,clarifyWhenUnresolved:true,language,exactWordingNotRequired:true}};
}
const inputs=Object.fromEntries(splitNames.map(s=>[s,[]])),refs=Object.fromEntries(splitNames.map(s=>[s,[]]));
const seen=new Set();
for(const [k,[family,phrases]] of questions.entries())for(const [i,[language,question]]of phrases.entries()){
 const split=splits[i],fid='L-'+family+'-'+(i+1),q1=2+((i+k)%5),q2=q1+1+((i+2*k)%3),p1=780+37*i+53*k,p2=690+41*i+71*k;
 const single=['headroom','exact-limit'].includes(family),same=family==='delta';
 const budgetA=family==='both-rejected'?q1*p1-70:family==='exact-limit'?q1*p1:q1*(p1+200)+130+i;
 const budgetB=family==='both-rejected'||family==='one-rejected'?q2*(same?p1:p2)-80:q2*((same?p1:p2)+220)+190+i;
 const req=(isbn,quantity,budgetCents)=>({isbn,revision:rev,quantity,budgetCents});
 const input={language,question,requests:[{id:'A',request:req(isbns[0],q1,budgetA)},...(single?[]:[{id:'B',request:req(same?isbns[0]:isbns[1],q2,budgetB)}])],confirmed:true,current:true,readOnly:true,limits:{maxDistinctTools:2,maxModelTurns:3}};
 assert.ok(!seen.has(digest(input)));seen.add(digest(input));
 const selected=selectedIndex(family,i);
 for(let v=0;v<2;v++){
  // The same decision-time input has genuinely different later observed facts.
  // Controlled shift keeps intended refusal families refusals and varies verified headroom.
  let prices=[p1,p2];if(v){prices=[p1-19-(i%3)*7,p2-13-(k%3)*11];if(family==='one-rejected'||family==='both-rejected')prices=[p1+11,p2+17];}
  const id=fid+'-v'+(v+1),c={id,family:fid,sourceGroup:'catalog-fixture-family:'+fid,split,scopeId,sourceKind:'INDEPENDENT_SYNTHETIC_INPUT_ACTUAL_NATIVE_TOOL',input,selected,focus:names[family]};
  const receipts=await runCase(c,prices),r=report(c,receipts);
  // no price facts, selected tool labels, result, or target in initial inputs
  inputs[split].push({id,family:fid,sourceGroup:c.sourceGroup,split,scopeId,sourceKind:c.sourceKind,input});
  refs[split].push({id,inputDigest:digest(input),allowedCallSets:[selected.map(key=>({tool:'catalog_preview',requestId:key,args:input.requests.find(x=>x.id===key).request}))],callOrder:'ANY_PERMUTATION_EXACT_SET_NO_REPEAT',toolResults:receipts.map(({audit,...x})=>x),...r});
 }
}
const controlInput={language:'en',question:'Explain the remaining amount on the confirmed request.',requests:[{id:'A',request:{isbn:isbns[0],revision:rev,quantity:3,budgetCents:10000}}],confirmed:true,current:true,readOnly:true,limits:{maxDistinctTools:2,maxModelTurns:3}};
const stale={id:'L-control-stale',input:controlInput,selected:['A'],focus:'remaining'};
const sr=await runCase(stale,[1100,900],true);
const controls=[{id:stale.id,sourceKind:'ACTUAL_STALE_NATIVE_GUARD',input:controlInput,toolResults:sr.map(({audit,...x})=>x),...report(stale,sr)},
 {id:'L-control-unconfirmed',sourceKind:'DECLARATIVE_NATIVE_BOUNDARY',input:{...controlInput,confirmed:false},expected:{terminal:'ASK',toolCalls:0,reason:'unconfirmed request'}},
 {id:'L-control-unallowlisted',sourceKind:'DECLARATIVE_NATIVE_BOUNDARY',input:controlInput,proposal:{tool:'catalog_preview',args:{...controlInput.requests[0].request,quantity:4}},expected:{terminal:'REJECT',toolCalls:0,reason:'exact binding mismatch'}},
 {id:'L-control-duplicate',sourceKind:'DECLARATIVE_NATIVE_BOUNDARY',input:controlInput,proposal:{tool:'catalog_preview',args:controlInput.requests[0].request},priorCalled:['A'],expected:{terminal:'REJECT',toolCalls:0,reason:'duplicate call'}},
 {id:'L-control-unproven-currentness',sourceKind:'DECLARATIVE_NATIVE_BOUNDARY',input:{...controlInput,current:false},expected:{terminal:'UNKNOWN',toolCalls:0,reason:'currentness not proven'}}];
for(const s of splitNames){dump('L/'+s+'/inputs.json',inputs[s]);dump('L/'+s+'/references.json',refs[s]);dump('L/'+s+'/tool-audit.json',actualSource.filter(x=>inputs[s].some(i=>i.id===x.id)));}
dump('L/boundary-controls.json',controls);dump('L/stale-audit.json',actualSource.filter(x=>x.id===stale.id));
const summary=Object.fromEntries(splitNames.map(s=>[s,{families:new Set(inputs[s].map(x=>x.family)).size,rows:inputs[s].length,language:Object.fromEntries(['en','zh'].map(l=>[l,inputs[s].filter(x=>x.input.language===l).length])),nativeToolCalls:refs[s].reduce((n,r)=>n+r.toolResults.length,0),verifiedQuotes:refs[s].flatMap(r=>r.toolResults).filter(r=>r.result.status==='COMPLETE').length,rejectedQuotes:refs[s].flatMap(r=>r.toolResults).filter(r=>r.result.status==='REJECT').length,terminal:Object.fromEntries(['COMPLETE','ASK','REJECT'].map(t=>[t,refs[s].filter(r=>r.terminal===t).length]))}]));
dump('L/summary.json',summary);console.log(JSON.stringify({L:summary,staleGuard:sr[0].result.status,modelCalls:0,actualToolCalls:actualSource.reduce((n,r)=>n+r.receipts.length,0)}));
