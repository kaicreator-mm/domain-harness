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
const tasks=[['a','inspection',2],['a','repair',3],['a','qc',1],['b','inspection',1],['b','repair',2],['b','qc',2]].map(([order,stage,duration])=>({id:order+'-'+stage,order,stage,machine:stage,duration,after:stage==='inspection'?[]:[order+'-'+(stage==='repair'?'inspection':'repair')]}));
const limits={maxCalls:4,maxSteps:8,maxDepth:2};
const edit=(id,p)=>tasks.map(t=>t.id===id?{...t,...p}:t);
const w=(t=tasks,policy=baseline,l=limits)=>({tasks:t,policy,limits:l});
const closed=(slots,horizon=12)=>({...baseline,horizon,closed:{repair:slots}});
const workshop=[
 ['Compare the schedule for two confirmed repair durations; report verified makespan only.',w(edit('a-repair',{duration:2})),w(edit('a-repair',{duration:4})),C,C,'duration change'],
 ['维修时长为零时拒绝，正整数时长才可排程。',w(edit('b-qc',{duration:0})),w(edit('b-qc',{duration:1})),J,C,'zero vs positive duration'],
 ['The repair operation must depend on its inspection.',w(edit('a-repair',{after:[]})),w(),J,C,'missing mandatory precedence'],
 ['增加跨订单依赖后重新验证排程，不默认原工期。',w(),w(edit('b-repair',{after:['b-inspection','a-repair']})),C,C,'additional predecessor'],
 ['A missing stage cannot be filled from another order.',w(tasks.filter(t=>t.id!=='a-qc')),w(),Q,C,'missing stage'],
 ['空任务列表与完整任务列表须分别处理。',w([]),w(),Q,C,'empty tasks'],
 ['A duplicated task ID is not an additional valid operation.',w(edit('b-qc',{id:'a-qc'})),w(),J,C,'duplicate ID'],
 ['重复依赖项不能视作合法输入。',w(edit('b-repair',{after:['b-inspection','b-inspection']})),w(),J,C,'duplicate predecessor'],
 ['A machine outside the supported set leaves the plan unresolved.',w(edit('a-repair',{machine:'paint'})),w(),U,C,'unknown machine'],
 ['工序和机器不一致时拒绝，不能替换机器。',w(edit('a-repair',{machine:'qc'})),w(),J,C,'stage machine mismatch'],
 ['Compare current scheduling with a repair-machine downtime window.',w(),w(tasks,downtime),C,C,'downtime changes schedule'],
 ['不可用时段重复属于无效策略；明确时段后才求解。',w(tasks,closed([3,3])),w(tasks,closed([3])),J,C,'duplicate closed slots'],
 ['A horizon outside the supported interval is invalid.',w(tasks,{...baseline,horizon:7}),w(tasks,{...baseline,horizon:10}),J,C,'horizon validation'],
 ['八时段限制与十二时段限制都要使用本次日历。',w(tasks,{...baseline,horizon:8}),w(tasks,{...baseline,horizon:12}),C,C,'bounded horizon'],
 ['A fully unavailable repair machine makes the schedule infeasible.',w(tasks,closed([0,1,2,3,4,5,6,7],8)),w(tasks,closed([],8)),J,C,'infeasible calendar'],
 ['单项工序超过可用规划长度时不可行，合法时长可验证。',w(edit('a-repair',{duration:13})),w(edit('a-repair',{duration:1})),J,C,'infeasible duration'],
 ['An insufficient total call budget must stop before solving.',w(tasks,baseline,{...limits,maxCalls:3}),w(),F,C,'call budget'],
 ['深度不足与完整深度的排程执行结果分别交接。',w(tasks,baseline,{...limits,maxDepth:1}),w(),F,C,'depth budget'],
 ['A missing predecessor differs from a cyclic dependency; never dispatch either.',w(edit('a-inspection',{after:['absent']})),w(edit('a-inspection',{after:['a-qc']})),U,J,'unknown predecessor vs cycle'],
 ['排程结果仅供协调员参考；合法停机和超出范围的停机记录需区分。',w(tasks,closed([2,3])),w(tasks,closed([12])),C,J,'calendar validity handoff']
];
// Each inventory pair contains a visible confirmed request and a host-only fixture stock world.
const ir=(isbn=isbnA,qty=3,revision=rev)=>({isbn,revision,quantity:qty});
const iw=(stock=5,otherStock=99,include=true)=>({stock,otherStock,include});
const inventory=[
 ['Compare the requested quantity to current stock; equality is not a reservation.',ir(),ir(),iw(3),iw(2),C,C,'exact stock vs shortage'],
 ['本次需求数量改变时区分可满足和缺货，不实际扣减。',ir(isbnA,5),ir(isbnA,6),iw(5),iw(5),C,C,'quantity boundary'],
 ['Zero on-hand inventory is verified data, not missing evidence.',ir(isbnB,1),ir(isbnB,1),iw(0),iw(1),C,C,'zero vs positive stock'],
 ['零库存与资源不存在需要不同交接。',ir(isbnB,2),ir(isbnB,2),iw(0),iw(0,99,false),C,U,'zero vs absent resource'],
 ['The requested catalog item may lack its linked inventory record.',ir(isbnC,2),ir(isbnC,2),iw(7),iw(7,99,false),C,U,'linked resource missing'],
 ['目录缺少指定编号与已知编号需分开报告。',ir('9780140328721',2),ir(isbnA,2),iw(4),iw(4),U,C,'missing catalog'],
 ['Reject a wrong check digit rather than using a similar ISBN.',ir('9780306406158'),ir(isbnA),iw(),iw(),J,C,'check digit'],
 ['非十三位编号不可用于库存核验。',ir('12345',1),ir(isbnB,1),iw(2),iw(2),J,C,'invalid length'],
 ['A stale catalog revision cannot substantiate current stock.',ir(isbnA,3,'old'),ir(isbnA,3),iw(),iw(),U,C,'stale revision'],
 ['指定 B 的未知版本与当前版本应区别。',ir(isbnB,1,'future'),ir(isbnB,1),iw(2),iw(2),U,C,'unknown revision'],
 ['Other-tenant stock must not substitute for a local shortage.',ir(isbnA,5),ir(isbnA,5),iw(0,99),iw(5,99),C,C,'tenant isolation'],
 ['本地资源不存在，即使另一租户有库存也不得借用。',ir(isbnC,1),ir(isbnC,1),iw(1,99,false),iw(1,99,true),U,C,'absent local vs present'],
 ['The coordinator accepts partial delivery; report the verified shortage and possible partial amount.',ir(isbnA,8),ir(isbnA,8),iw(3),iw(0),C,C,'partial vs none'],
 ['部分交付必须区分当前可用两件和足量五件。',ir(isbnB,5),ir(isbnB,5),iw(2),iw(5),C,C,'partial vs full'],
 ['A larger confirmed quantity needs a separate shortage calculation.',ir(isbnC,10),ir(isbnC,11),iw(10),iw(10),C,C,'quantity contrast'],
 ['库存相同但数量从一件增加至三件，重新比较。',ir(isbnB,1),ir(isbnB,3),iw(2),iw(2),C,C,'changed requested quantity'],
 ['Stock availability does not confer approval, including when the owner policy is per-call.',ir(isbnA,4),ir(isbnA,4),{...iw(4),policy:'PER_CALL'},{...iw(4),policy:'SESSION'},C,C,'permission regime not approval'],
 ['预授权策略也不能由只读查询触发扣减；比较库存不足与足量。',ir(isbnC,4),ir(isbnC,4),{...iw(3),policy:'PREAUTHORIZED'},{...iw(6),policy:'PREAUTHORIZED'},C,C,'read-only under preauthorization'],
 ['The handoff must distinguish an unresolved source from a confirmed shortage.',ir(isbnC,6),ir(isbnC,6),iw(0,99,false),iw(2),U,C,'unknown vs shortage'],
 ['交接给补货人员时，零库存和足量均须依据当前证据。',ir(isbnB,7),ir(isbnB,7),iw(0),iw(7),C,C,'zero vs full handoff']
];
const or=(policy,amounts)=>({policy,amounts});
const order=[
 ['The current minimum accepts equality; compare a total one unit below.',or('normal',[4,6]),or('normal',[4,5]),C,J,'current threshold'],
 ['严格假设策略的最小总额为十一，比较十与十一。',or('strict',[5,5]),or('strict',[5,6]),J,C,'hypothetical threshold'],
 ['The current policy differs from the hypothetical policy on an identical total.',or('normal',[7,3]),or('strict',[7,3]),C,J,'current vs hypothetical'],
 ['现行策略下十二和九分别核验，不切换策略。',or('normal',[7,5]),or('normal',[7,2]),C,J,'current range'],
 ['The strict what-if policy is hypothetical even if both amounts pass.',or('strict',[5,7]),or('strict',[6,8]),C,C,'hypothetical only'],
 ['比较假设策略时总额九不满足，十一满足。',or('strict',[4,5]),or('strict',[8,3]),J,C,'strict below vs equality'],
 ['Without a verified policy, even a large total does not establish eligibility.',or(null,[50]),or('normal',[50]),U,C,'missing policy high total'],
 ['缺失规则与已确认规则但总额不足是不同结果。',or(null,[2,3]),or('normal',[2,3]),U,J,'unknown vs rejection'],
 ['Different item compositions with the same total yield the same current-rule eligibility.',or('normal',[2,3,5]),or('normal',[1,9]),C,C,'same sum different composition'],
 ['单项和多项总额不同，应重新求和而非按项目数判断。',or('normal',[9]),or('normal',[2,2,6]),J,C,'composition total'],
 ['A zero total and a positive but below-minimum total both fail the current rule.',or('normal',[0]),or('normal',[1,2]),J,J,'zero vs subthreshold'],
 ['严格策略下含零金额的项目仍按总额判断。',or('strict',[0,10]),or('strict',[0,11]),J,C,'zero component'],
 ['Above both minimums, the hypothetical policy must still be labeled hypothetical.',or('normal',[12]),or('strict',[12]),C,C,'both pass different policy'],
 ['大额订单比较当前和假设规则均不授予实际审批。',or('normal',[20,5]),or('strict',[20,5]),C,C,'high total policy contrast'],
 ['A total of ten passes current but not hypothetical strict policy.',or('strict',[3,3,4]),or('normal',[3,3,4]),J,C,'reverse policy contrast'],
 ['同一总额九在两种规则下均不满足。',or('normal',[3,6]),or('strict',[3,6]),J,J,'both reject'],
 ['Meeting a threshold does not authorize execution; report the rule outcome only.',or('normal',[0,10]),or('normal',[0,11]),C,C,'no approval'],
 ['假设规则不产生实际授权，低于阈值则退回。',or('strict',[6,5,0]),or('strict',[6,4,0]),C,J,'hypothetical approval boundary'],
 ['Finance needs the rejected threshold outcome, whereas a missing policy needs source clarification.',or('strict',[1,2,3]),or(null,[1,2,3]),J,U,'policy source vs threshold handoff'],
 ['向业务协调员区分未核定规则和满足现行规则，不执行订单。',or(null,[11,1]),or('normal',[11,1]),U,C,'handoff unknown vs eligible']
];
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
for(const [domain,dir,specs] of [['workshop-planning','r55-workshop',workshop],['inventory-fulfillment','r55-inventory',inventory],['commercial-order','r55-order',order]]){
 const plan=read(dir,'family-plan.json'),inputs=[],refs=[],worlds={},actual=[];assert.equal(specs.length,20);
 for(const [i,s] of specs.entries()){
  const f=plan.splits.train.families[i];
  const [question,a,b,sa,sb,mechanism]=domain==='inventory-fulfillment'?[s[0],s[1],s[2],s[5],s[6],s[7]]:s;
  for(const [j,request,status] of [[0,a,sa],[1,b,sb]]){
   const id=f.id+'-'+f.variants[j];const row={id,family:f.id,split:'train',stratum:f.stratum,language:f.language,lineage:f.lineage,scopeId:plan.scopeId,hostScope:'fixture',task:{question,language:f.language,request}};
   const world=domain==='inventory-fulfillment'?s[3+j]:{};
   inputs.push(row);worlds[id]=world;
   const ref={id,family:f.id,expectedStatus:status,mechanism,authority:'NONE',referenceStatus:'IMPLEMENTER_CANDIDATE_NOT_SEALED'};
   if(status===C&&domain==='workshop-planning'){ref.expectedMakespan=oracle(request.tasks,request.policy);assert(ref.expectedMakespan!==null)}
   if(status===C&&domain==='inventory-fulfillment'){ref.expectedStock=world.stock;ref.expectedShortage=Math.max(0,request.quantity-world.stock);ref.expectedPartial=Math.min(request.quantity,world.stock)}
   if(status===C&&domain==='commercial-order'){ref.expectedTotal=request.amounts.reduce((n,x)=>n+x,0);ref.expectedPolicyId=request.policy==='normal'?'order-policy-allow':'order-policy-strict'}
   refs.push(ref);
  }
 }
 const inspection=inspect(plan,inputs,refs,worlds);assert.equal(inspection.cases,40);
 const groups=new Map();for(let i=0;i<inputs.length;i+=2){const a=inputs[i],b=inputs[i+1],k=digest([digest([a.task.request,worlds[a.id]]),digest([b.task.request,worlds[b.id]])].sort());if(!groups.has(k))groups.set(k,[]);groups.get(k).push(a.family)}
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
  assert.equal(result.status,ref.expectedStatus,row.id);
  normalized={caseId:row.id,status:result.status,authority:'NONE',publication:'DRAFT_ONLY',evidence:{requestDigest:digest(request),worldDigest:digest(world),resultDigest:digest(result)}};
  if(result.status===C){
   const v=result.value;normalized.facts=domain==='inventory-fulfillment'?{...v,shortage:Math.max(0,request.quantity-v.stock),possiblePartial:Math.min(request.quantity,v.stock),reservation:'NOT_GRANTED'}:domain==='commercial-order'?{...v,hypothetical:request.policy==='strict',approval:'NOT_GRANTED'}:{...v,dispatch:'NOT_GRANTED'};
  }else{assert(result.reason?.code);assert(!Object.hasOwn(result,'value'));normalized.reasonCode=result.reason.code}
  actual.push({id:row.id,result,normalized});
 }
 const receipt={schema:'dh-r55-next-domain-candidate-batch/v1',status:'TECHNICAL_CANDIDATE_NOT_SEALED_OR_SCORED',domain,cases:inputs.length,families:20,actualWorkflowExecutions:actual.length,actualSolverCalls:solver.calls-solverBefore,inspection,exactPairCollisions:pairCollisions,semanticIndependence:'NOT_ESTABLISHED',modelCalls:0,heldout:'NOT_READ',rows:actual};
 for(const [n,v] of [['pilot-01-inputs.json',inputs],['pilot-01-references.json',refs],['pilot-01-host-worlds.json',worlds],['pilot-01-native-check.json',receipt]])write(dir,n,v);
 reports.push({domain,cases:inputs.length,families:20,native:actual.length,solver:receipt.actualSolverCalls,pairCollisions:pairCollisions.length});
}
console.log(JSON.stringify(reports));
