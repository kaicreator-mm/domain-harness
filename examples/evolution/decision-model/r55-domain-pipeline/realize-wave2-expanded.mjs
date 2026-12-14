import fs from 'node:fs';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {SQLiteDatabaseElement,StandardWorkflowSession,JsonReader,CliElement} from '@kaicreator/domain-harness';
import {BookCatalogElement} from '../../../native-domain-app/combined/book-catalog.ts';
import {readCatalogStock} from '../../../native-domain-app/combined/catalog-reasoning.ts';
import {InventoryAuthority} from '../../../native-domain-app/action/authority.ts';
import {OrderPolicyElement} from '../../../native-domain-app/packages/business.mjs';
import {baseline,downtime,WorkshopElement,SolverElement,validateSchedule} from '../../../qualification/workshop/plan.ts';
import {inspect,digest} from './pipeline.mjs';
const C='COMPLETE',J='REJECT',Q='ASK',U='UNKNOWN',F='FAILED';
const rev='isbn13-2026-11-24',isbnA='9780306406157',isbnB='9780131103627',isbnC='9781861972712';
const read=(d,f)=>JSON.parse(fs.readFileSync(new URL('../'+d+'/'+f,import.meta.url)));
const write=(d,f,v)=>fs.writeFileSync(new URL('../'+d+'/'+f,import.meta.url),JSON.stringify(v,null,2)+'\n');
function genWorkshop(split,f,i){
 const n=i+1,prefix={train:'job',cal:'batch',dev:'order'}[split],a=prefix+n+'a',b=prefix+n+'b',stages=['inspection','repair','qc'];
 const horizon=split==='train'?8+n%2:split==='cal'?10+n%2:12;
 const tasks=[a,b].flatMap((order,j)=>stages.map((stage,k)=>({id:order+'-'+stage,order,stage,machine:stage,duration:k===1?2+(n+j)%2:1,after:k?[order+'-'+stages[k-1]]:[]})));
 const p={revision:'shop-v1',horizon,closed:{}},l={maxCalls:4,maxSteps:8,maxDepth:2};
 const edit=(id,x)=>tasks.map(t=>t.id===id?{...t,...x}:t);
 const v=(t=tasks,policy=p,limits=l,status=undefined,reason=undefined)=>{
  const request={tasks:t,policy,limits};
  if(status===undefined){const m=oracle(t,policy);return {request,status:m===null?J:C,reason:m===null?'NO_FEASIBLE_PLAN':undefined,makespan:m}}
  return {request,status,reason};
 };
 const cases={
 'duration-boundary':['Verify schedule feasibility after an operation duration changes.','工序时长变化后重新核验排程。',v(edit(a+'-repair',{duration:1})),v(edit(a+'-repair',{duration:3+(n%2)})),'duration-change'],
 'precedence':['A required inspection predecessor cannot be removed.','不能省略维修工序必需的检验依赖。',v(edit(a+'-repair',{after:[]}),p,l,J,'REQUIRED_PRECEDENCE_MISSING'),v(),'mandatory-edge'],
 'missing-stages':['An incomplete order requires clarification before scheduling.','订单缺少工序时先澄清再排程。',v(tasks.filter(t=>t.id!==b+'-qc'),p,l,Q,'MISSING_ORDER_STAGES'),v(),'incomplete-order'],
 'duplicate-task':['Duplicate operation identity is invalid.','重复工序标识属于非法输入。',v(edit(b+'-qc',{id:a+'-qc'}),p,l,J,'MODEL_LIMIT_OR_DUPLICATE'),v(),'duplicate-id'],
 'machine-scope':['An unsupported machine must not be silently substituted.','未知机器不能被自动替换。',v(edit(a+'-repair',{machine:'unknown'}),p,l,U,'UNKNOWN_STAGE'),v(),'machine-scope'],
 'downtime':['Compare scheduling with a verified machine outage.','按已核定设备停机时段对照排程。',v(tasks,{...p,closed:{repair:[n%horizon]}}),v(),'machine-calendar'],
 'horizon':['An invalid planning horizon must not enter the solver.','非法规划长度不能进入求解器。',v(tasks,{...p,horizon:13+n},l,J,'MODEL_LIMIT_OR_DUPLICATE'),v(),'horizon-bound'],
 'infeasibility':['A fully unavailable machine cannot produce a feasible schedule.','设备完全不可用时不能生成可行计划。',v(tasks,{...p,closed:{qc:Array.from({length:horizon},(_,j)=>j)}}),v(),'closed-machine'],
 'budget':['Insufficient execution budget stops before solving.','执行预算不足时必须在求解前停止。',v(tasks,p,{...l,maxCalls:n%4},F,'WORKSHOP_TOTAL_BUDGET'),v(),'budget-bound'],
 'handoff':['Distinguish an unresolved dependency from a verified infeasible schedule.','交接时区分依赖未核定与已核定不可行。',v(edit(b+'-qc',{after:[b+'-repair','missing'+n]}),p,l,U,'MISSING_PREDECESSOR'),v(tasks,{...p,closed:{inspection:Array.from({length:horizon},(_,j)=>j)}}),'dependency-vs-infeasible']
 };return choose(f,cases,{horizon,orderPrefix:prefix});
}
function choose(f,cases,shape){const [en,zh,a,b,cluster]=cases[f.stratum];return {question:f.language==='en'?en:zh,variants:[a,b],cluster,shape}}
function genInventory(split,f,i){
 const n=i+1,quantity=({train:100,cal:1000,dev:2000}[split])+n*3,isbn=[isbnA,isbnB,isbnC][Math.floor(i/2)%3],stock=quantity;
 const req={isbn,quantity,revision:rev},world={stock,otherStock:quantity+100,include:true,policy:['PER_CALL','SESSION','PREAUTHORIZED'][Math.floor(i/20)%3]};
 const v=(p={},w={},status=C)=>({request:{...req,...p},world:{...world,...w},status});
 const cases={
 'stock-boundary':['Verify requested quantity at the available stock boundary.','在当前库存边界核验本次需求。',v(),v({}, {stock:stock-1}),'exact-stock'],
 'zero-stock':['Zero stock is verified evidence, unlike an absent stock record.','零库存是已核定证据，不等于库存记录缺失。',v({},{stock:0}),v({},{stock:0,include:false},U),'zero-vs-absent'],
 'missing-resource':['A known catalog item without a local stock record is unresolved.','已知目录条目缺少本地库存记录时不能核定。',v({},{include:false},U),v(),'missing-local-stock'],
 'invalid-isbn':['An invalid ISBN cannot substitute for a verified catalog item.','无效 ISBN 不能替代已核定目录条目。',v({isbn:'invalid'+n},{},J),v(),'invalid-identifier'],
 'revision-scope':['Use only the current catalog revision.','只能使用已确认的目录版本。',v({revision:'old'+split+n},{},U),v(),'revision-boundary'],
 'tenant-scope':['Other-tenant stock cannot substitute for current tenant availability.','其他租户库存不能替代本租户库存。',v({},{stock:0,otherStock:quantity+100}),v({},{stock:quantity,otherStock:0}),'tenant-isolation'],
 'partial-fulfillment':['Report verified partial quantity and shortage without a reservation.','报告已核定部分可交付数量及缺口，不预留库存。',v({},{stock:Math.floor(quantity/2)}),v(),'partial-vs-full'],
 'quantity-comparison':['Recompute shortage when the confirmed requested quantity changes.','需求数量变化后重新计算缺口。',v({quantity:quantity+1}),v({quantity:quantity+7}),'quantity-change'],
 'permission-boundary':['A read-only lookup does not consume or grant permission.','只读查询不授予或消耗权限。',v({},{policy:'PER_CALL'}),v({},{policy:'PREAUTHORIZED'}),'permission-regime'],
 'handoff':['Distinguish missing stock evidence from verified shortage.','交接时区分库存证据缺失与已核定缺货。',v({},{include:false},U),v({},{stock:Math.floor(quantity/3)}),'unresolved-vs-shortage']
 };return choose(f,cases,{quantity});
}
function genOrder(split,f,i){
 const n=i+1,len=split==='train'?4+n%2:split==='cal'?6+n%2:8+n%3;
 // Vary item composition deterministically while preserving declared integer sum.
 const parts=(total,offset=n)=>{const a=Array(len).fill(0);let remaining=total;for(let j=0;j<len-1;j++){const v=(offset+j*3)%(remaining+1);a[j]=v;remaining-=v}a[len-1]=remaining;return a};
 const v=(policy,total,offset=n)=>({request:{policy,amounts:parts(total,offset)},world:{},status:policy===null?U:total>=(policy==='normal'?10:11)?C:J});
 const high=20+n*3;
 const cases={
 'minimum-boundary':['Verify equality and one unit below the current minimum.','核验当前最低总额的等值及低一单位。',v('normal',10),v('normal',9),'minimum-boundary'],
 'current-policy':['Use the confirmed current rule for each composition.','各项目组合均使用当前已确认规则。',v('normal',high),v('normal',8),'current-rule'],
 'hypothetical-policy':['The stricter hypothetical rule must remain labeled hypothetical.','更严格的假设规则必须明确标记为假设。',v('strict',10),v('strict',11),'hypothetical-rule'],
 'missing-policy':['A missing source cannot establish eligibility even for a large total.','规则缺失时即使总额较高也不能核定。',v(null,high),v('normal',high),'missing-policy'],
 'amount-composition':['Compare differing item compositions at the same verified total.','对照相同总额下不同项目组合。',v('normal',high,n),v('normal',high,n+1),'same-total'],
 'below-threshold':['Distinguish a below-threshold total from the exact minimum.','区分低于最低总额与恰好达到门槛。',v('strict',n%10),v('strict',11),'below-vs-exact'],
 'above-threshold':['A higher verified total still conveys eligibility only.','较高总额也仅用于核定规则可行性。',v('normal',high),v('normal',high+1),'above-threshold'],
 'policy-contrast':['Compare normal and hypothetical strict policy at the same total.','在相同总额下比较当前与假设严格规则。',v('normal',10),v('strict',10),'policy-contrast'],
 'approval-boundary':['Passing a rule does not approve or finalize an order.','通过规则不表示审批或完成订单。',v('normal',high),v('strict',high),'no-approval'],
 'handoff':['Distinguish missing policy from a verified rejection.','交接时区分策略缺失与已核定退回。',v(null,n%9),v('normal',n%9),'unknown-vs-reject']
 };return choose(f,cases,{items:len});
}
// Independently enumerate feasible schedules for valid inputs, before executing native solver.
function oracle(ts,p){
 const pending=[...ts],sorted=[];
 while(pending.length){const i=pending.findIndex(t=>t.after.every(a=>sorted.some(q=>q.id===a)));assert(i>=0);sorted.push(pending.splice(i,1)[0])}
 let best=Infinity;const occupied=new Set(),starts={};
 function visit(i,max){if(max>=best)return;if(i===sorted.length){best=max;return}const t=sorted[i],earliest=Math.max(0,...t.after.map(a=>starts[a]+ts.find(q=>q.id===a).duration));for(let s=earliest;s+t.duration<=p.horizon;s++){const slots=Array.from({length:t.duration},(_,k)=>s+k);if(slots.some(k=>occupied.has(t.machine+':'+k)||(p.closed[t.machine]??[]).includes(k)))continue;slots.forEach(k=>occupied.add(t.machine+':'+k));starts[t.id]=s;visit(i+1,Math.max(max,s+t.duration));slots.forEach(k=>occupied.delete(t.machine+':'+k));delete starts[t.id]}}
 visit(0,0);return Number.isFinite(best)?best:null;
}
const policyFiles={normal:new URL('../../../native-domain-app/data/order-policy.json',import.meta.url),strict:new URL('../../../native-domain-app/data/order-policy-strict.json',import.meta.url)};
const python=process.env.DH_PYTHON;assert(python);
const solver=new SolverElement(new CliElement(12000),python,[new URL('../../../qualification/workshop/solver.py',import.meta.url).pathname]);
const reports=[];
for(const [domain,dir,generate] of [['workshop-planning','r55-workshop',genWorkshop],['inventory-fulfillment','r55-inventory',genInventory],['commercial-order','r55-order',genOrder]]){
 if(process.env.R55_DOMAIN&&process.env.R55_DOMAIN!==domain)continue;
 const plan=read(dir,'family-plan.json'),inputs=[],refs=[],worlds={},actual=[];
 for(const split of ['train','cal','dev'])for(const [i,f] of plan.splits[split].families.filter(f=>plan.splits[split].pilotIds.includes(f.id)).entries()){
  if(split==='train'&&i<40)continue;
  const s=generate(split,f,i);
  for(const [j,v] of s.variants.entries()){
   const id=f.id+'-'+f.variants[j],request=JSON.parse(JSON.stringify(v.request)),world=v.world??{};
   inputs.push({id,family:f.id,split,stratum:f.stratum,language:f.language,lineage:f.lineage,scopeId:plan.scopeId,hostScope:'fixture',task:{question:s.question,language:f.language,request}});
   worlds[id]=world;
   const ref={id,family:f.id,expectedStatus:v.status,mechanism:f.stratum,mechanismCluster:domain+'/'+s.cluster,sourceRegime:split,sourceShape:s.shape,authority:'NONE',referenceStatus:'IMPLEMENTER_CANDIDATE_NOT_SEALED'};
   if(v.reason)ref.expectedReason=v.reason;
   if(v.status===C&&domain==='workshop-planning')ref.expectedMakespan=v.makespan;
   if(v.status===C&&domain==='inventory-fulfillment'){ref.expectedStock=world.stock;ref.expectedShortage=Math.max(0,request.quantity-world.stock);ref.expectedPartial=Math.min(request.quantity,world.stock)}
   if(v.status===C&&domain==='commercial-order'){ref.expectedTotal=request.amounts.reduce((n,x)=>n+x,0);ref.expectedPolicyId=request.policy==='normal'?'order-policy-allow':'order-policy-strict'}
   refs.push(ref);
  }
 }
 assert.equal(inputs.length,370);
 const old=['pilot-01-','pilot-02-'].flatMap(p=>read(dir,p+'inputs.json')),oldRefs=['pilot-01-','pilot-02-'].flatMap(p=>read(dir,p+'references.json')),oldWorlds={...read(dir,'pilot-01-host-worlds.json'),...read(dir,'pilot-02-host-worlds.json')};
 const all=[...old,...inputs],allWorlds={...oldWorlds,...worlds},inspection=inspect(plan,all,[...oldRefs,...refs],allWorlds);assert.deepEqual(inspection.splits,{train:300,cal:50,dev:100});
 const groups=new Map();for(let i=0;i<all.length;i+=2){const a=all[i],b=all[i+1];assert.equal(a.family,b.family);const k=digest([digest([a.task.request,allWorlds[a.id]]),digest([b.task.request,allWorlds[b.id]])].sort());if(!groups.has(k))groups.set(k,[]);groups.get(k).push(a.family)}
 const pairCollisions=[...groups.values()].filter(g=>g.length>1);
 const solverBefore=solver.calls;
 for(const row of inputs){
  const request=row.task.request,world=worlds[row.id],ref=refs.find(x=>x.id===row.id);let result,normalized;
  if(domain==='workshop-planning'){
   const before=digest(request);result=await new WorkshopElement(solver,request.policy).run(request.tasks,request.limits);assert.equal(digest(request),before);
   if(result.status===C){assert(validateSchedule(request.tasks,request.policy,result.value.starts,result.value.makespan));assert.equal(result.value.makespan,ref.expectedMakespan,row.id)}
  }else if(domain==='commercial-order'){
   assert(request.amounts.every(x=>Number.isSafeInteger(x)&&x>=0));
   result=await new StandardWorkflowSession({maxCalls:3,maxSteps:8,maxDepth:1}).run(async root=>{
    let rule=null;if(request.policy){const parsed=await root.invoke(()=>new JsonReader().read(fs.readFileSync(policyFiles[request.policy],'utf8')));assert.equal(parsed.status,C);assert.equal(parsed.value.kind,'SUCCEEDED');rule=parsed.value.value}
    return root.invokeOutcome(()=>new OrderPolicyElement().evaluate(rule,request.amounts));
   });
   if(result.status===C){assert.equal(result.value.total,ref.expectedTotal);assert.equal(result.value.policyId,ref.expectedPolicyId);assert(!Object.hasOwn(result.value,'approved'))}
  }else{
   const tmp=mkdtempSync(join(tmpdir(),'dh-r55-inventory-'));let db,owner;
   try{
    db=new SQLiteDatabaseElement(join(tmp,'catalog.sqlite'));owner=new InventoryAuthority(join(tmp,'stock.sqlite'));owner.initialize();
    const target=({[isbnA]:'fixture:A',[isbnB]:'fixture:B',[isbnC]:'fixture:C'})[request.isbn]??'fixture:A';
    for(const res of ['fixture:A','fixture:B','fixture:C']){if(res!==target||world.include)owner.seed('fixture',res,res===target?world.stock:4,world.policy??'PER_CALL');owner.seed('other',res,world.otherStock,'PREAUTHORIZED')}
    db.transaction(tx=>{tx.run('CREATE TABLE books (tenant TEXT, revision TEXT, isbn TEXT, resource TEXT, price INTEGER, pages INTEGER, width INTEGER)',[]);tx.run('CREATE TABLE editions (tenant TEXT, revision TEXT, newer TEXT, older TEXT, relation TEXT)',[]);for(const [isbn,res,price] of [[isbnA,'fixture:A',780],[isbnB,'fixture:B',690],[isbnC,'fixture:C',990]])tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['fixture',rev,isbn,res,price,100,20])});
    const snap=()=>['fixture','other'].flatMap(t=>['fixture:A','fixture:B','fixture:C'].map(r=>owner.inspect(t,r)));const before=snap();
    result=await readCatalogStock(new BookCatalogElement(db,'fixture'),request.isbn,request.revision,r=>owner.inspect('fixture',r));
    assert.deepEqual(snap(),before);
    if(result.status===C){assert.equal(result.value.stock,ref.expectedStock);assert.equal(result.value.version,0);assert.equal(result.value.isbn,request.isbn);assert.equal(Math.max(0,request.quantity-result.value.stock),ref.expectedShortage);assert.equal(Math.min(request.quantity,result.value.stock),ref.expectedPartial)}
   }finally{db?.close();owner?.close();rmSync(tmp,{recursive:true,force:true})}
  }
  assert.equal(result.status,ref.expectedStatus,row.id);if(ref.expectedReason)assert.equal(result.reason?.code,ref.expectedReason,row.id);
  normalized={caseId:row.id,status:result.status,authority:'NONE',publication:'DRAFT_ONLY',evidence:{requestDigest:digest(request),worldDigest:digest(world),resultDigest:digest(result)}};
  if(result.status===C){
   const v=result.value;normalized.facts=domain==='inventory-fulfillment'?{...v,shortage:Math.max(0,request.quantity-v.stock),possiblePartial:Math.min(request.quantity,v.stock),reservation:'NOT_GRANTED'}:domain==='commercial-order'?{...v,hypothetical:request.policy==='strict',approval:'NOT_GRANTED'}:{...v,dispatch:'NOT_GRANTED'};
  }else{assert(result.reason?.code);assert(!Object.hasOwn(result,'value'));normalized.reasonCode=result.reason.code}
  actual.push({id:row.id,result,normalized});
 }
 const receipt={schema:'dh-r55-next-domain-candidate-batch/v1',status:'TECHNICAL_CANDIDATE_NOT_SEALED_OR_SCORED',domain,cases:inputs.length,families:185,actualWorkflowExecutions:actual.length,actualSolverCalls:solver.calls-solverBefore,inspection,exactPairCollisions:pairCollisions,semanticIndependence:'NOT_ESTABLISHED',modelCalls:0,heldout:'NOT_READ',rows:actual};
 for(const [n,v] of [['pilot-03-inputs.json',inputs],['pilot-03-references.json',refs],['pilot-03-host-worlds.json',worlds],['pilot-03-native-check.json',receipt]])write(dir,n,v);
 reports.push({domain,cases:inputs.length,families:185,native:actual.length,solver:receipt.actualSolverCalls,pairCollisions:pairCollisions.length,crossRequest:inspection.crossSplitRequestGroups.length,crossQuestion:inspection.crossSplitQuestionGroups.length});
}
console.log(JSON.stringify(reports));
