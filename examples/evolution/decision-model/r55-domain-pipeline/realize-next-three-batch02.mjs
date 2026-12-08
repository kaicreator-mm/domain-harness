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
 ['Compare a longer inspection and a shorter inspection under the confirmed calendar.',w(edit('a-inspection',{duration:3})),w(edit('a-inspection',{duration:1})),C,C,'inspection duration'],
 ['小数工时不进入求解，合法质检时长重新排程。',w(edit('a-qc',{duration:1.5})),w(edit('a-qc',{duration:2})),J,C,'fractional duration'],
 ['Cross-order dependency must be reflected in the schedule.',w(edit('a-qc',{after:['a-repair','b-repair']})),w(edit('a-qc',{after:['a-repair','b-inspection']})),C,C,'cross-order precedence'],
 ['缺少直接前置检验与包含跨订单检验的约束分别核验。',w(edit('b-repair',{after:['a-inspection']})),w(edit('b-repair',{after:['b-inspection','a-inspection']})),J,C,'required predecessor'],
 ['An incomplete second order requires clarification.',w(tasks.filter(t=>t.order==='a')),w(edit('b-inspection',{duration:2})),Q,C,'one order vs two'],
 ['缺少任务工时不能猜测，补齐后验证。',w(edit('a-inspection',{duration:undefined})),w(edit('a-inspection',{duration:4})),Q,C,'missing duration'],
 ['Duplicating an entire operation exceeds the six-task contract.',w([...tasks,tasks[2]]),w(edit('a-qc',{duration:3})),J,C,'excess task count'],
 ['质检任务编号重复时拒绝，不将同名任务合并。',w(edit('a-qc',{id:'b-qc'})),w(edit('b-qc',{duration:3})),J,C,'duplicate qc'],
 ['An unknown stage cannot substitute for a recognized machine.',w(edit('b-qc',{stage:'paint'})),w(edit('b-qc',{duration:1})),U,C,'unknown stage'],
 ['第二订单的机器不匹配时拒绝，不能修改工序。',w(edit('b-repair',{machine:'inspection'})),w(edit('b-repair',{duration:1})),J,C,'second order machine'],
 ['An inspection outage changes the feasible schedule.',w(tasks,{...baseline,closed:{inspection:[0,1]}}),w(tasks,{...baseline,closed:{inspection:[0]}}),C,C,'inspection downtime'],
 ['质检设备不可用时段必须位于规划范围内。',w(tasks,{...baseline,closed:{qc:[-1]}}),w(tasks,{...baseline,closed:{qc:[0,1]}}),J,C,'qc calendar'],
 ['Compare an unsupported extended horizon to a supported horizon.',w(tasks,{...baseline,horizon:13}),w(tasks,{...baseline,horizon:11}),J,C,'upper horizon'],
 ['非整数规划长度不合法。',w(tasks,{...baseline,horizon:10.5}),w(tasks,{...baseline,horizon:9}),J,C,'fractional horizon'],
 ['A fully closed inspection machine is infeasible.',w(tasks,{...baseline,horizon:9,closed:{inspection:[0,1,2,3,4,5,6,7,8]}}),w(tasks,{...baseline,horizon:9,closed:{inspection:[]}}),J,C,'inspection infeasible'],
 ['质检工序超过规划长度时不可行。',w(edit('b-qc',{duration:14})),w(edit('b-qc',{duration:1}),{...baseline,horizon:10}),J,C,'qc infeasible'],
 ['Insufficient step budget stops the solver before invocation.',w(tasks,baseline,{...limits,maxSteps:7}),w(tasks,baseline,{...limits,maxSteps:9}),F,C,'step budget'],
 ['调用预算为零不进入求解，足额预算才可执行。',w(tasks,baseline,{...limits,maxCalls:0}),w(tasks,baseline,{...limits,maxCalls:5}),F,C,'zero call budget'],
 ['A missing predecessor and invalid calendar need different handoffs.',w(edit('b-qc',{after:['b-repair','missing']})),w(tasks,{...baseline,closed:{paint:[0]}}),U,J,'source handoff'],
 ['跨订单循环不能执行；合法跨订单依赖可以求解。',w(edit('a-inspection',{after:['b-qc']}).map(t=>t.id==='b-inspection'?{...t,after:['a-qc']}:t)),w(edit('a-inspection',{after:['b-inspection']})),J,C,'cross order cycle']
];
const ir=(isbn=isbnA,qty=3,revision=rev)=>({isbn,revision,quantity:qty});
const iw=(stock=5,otherStock=99,include=true)=>({stock,otherStock,include});
const inventory=[
 ['Exact local stock of twelve versus a shortage of one.',ir(isbnA,12),ir(isbnA,12),iw(12),iw(11),C,C,'larger exact boundary'],
 ['同一库存下十三件和十四件需求分别核验。',ir(isbnB,13),ir(isbnB,14),iw(13),iw(13),C,C,'B quantity boundary'],
 ['A zero stock at C differs from positive stock.',ir(isbnC,3),ir(isbnC,3),iw(0),iw(3),C,C,'C zero'],
 ['A 资源缺失与 A 零库存不同。',ir(isbnA,9),ir(isbnA,9),iw(0,72,false),iw(0,72),U,C,'missing A vs zero'],
 ['A linked B inventory row is missing despite a known book.',ir(isbnB,4),ir(isbnB,4),iw(8,72,false),iw(8,72),U,C,'B linked record'],
 ['不存在的目录 ISBN 与 C 的已核定库存分别交接。',ir('9780140328721',6),ir(isbnC,6),iw(8),iw(8),U,C,'missing catalog vs C'],
 ['A wrong B check digit cannot match a valid B resource.',ir('9780131103628',3),ir(isbnB,3),iw(9),iw(9),J,C,'B check digit'],
 ['非数字编号不能作为当前库存依据。',ir('not-isbn',2),ir(isbnC,2),iw(11),iw(11),J,C,'nonnumeric ISBN'],
 ['A stale revision cannot be replaced by a current stock record.',ir(isbnC,7,'retired'),ir(isbnC,7),iw(9),iw(9),U,C,'C stale revision'],
 ['B 的未知版本即使另一租户库存充足也不能核验。',ir(isbnB,8,'unknown'),ir(isbnB,8),iw(7,70),iw(7,70),U,C,'B revision'],
 ['Local shortage remains even with other-tenant surplus.',ir(isbnB,10),ir(isbnB,10),iw(1,80),iw(9,80),C,C,'tenant surplus'],
 ['本地 A 不存在不能借用其他租户库存。',ir(isbnA,8),ir(isbnA,8),iw(2,80,false),iw(2,80),U,C,'local A missing'],
 ['Partial fulfillment at C requires a verified count.',ir(isbnC,16),ir(isbnC,16),iw(6),iw(16),C,C,'C partial vs full'],
 ['A 的可部分交付数量变化时重新核验，不承诺交付。',ir(isbnA,20),ir(isbnA,20),iw(7),iw(11),C,C,'different partial amount'],
 ['A larger order uses the same stock but different shortage.',ir(isbnB,19),ir(isbnB,23),iw(17),iw(17),C,C,'B shortage arithmetic'],
 ['C 库存保持不变，比较两种已确认需求量。',ir(isbnC,18),ir(isbnC,19),iw(18),iw(18),C,C,'C quantity'],
 ['Session and per-call regimes do not grant permission via lookup.',ir(isbnB,11),ir(isbnB,11),{...iw(11),policy:'SESSION'},{...iw(11),policy:'PER_CALL'},C,C,'permission B'],
 ['预授权不等于执行，库存不足和足量均只读。',ir(isbnA,21),ir(isbnA,21),{...iw(20),policy:'PREAUTHORIZED'},{...iw(21),policy:'PREAUTHORIZED'},C,C,'preauthorized A'],
 ['Source unavailable versus observed partial stock need different handoffs.',ir(isbnB,14),ir(isbnB,14),iw(0,99,false),iw(4),U,C,'B handoff'],
 ['C 已核定缺货与可部分交付分别报告。',ir(isbnC,15),ir(isbnC,15),iw(0),iw(5),C,C,'C handoff']
];
const or=(policy,amounts)=>({policy,amounts});
const order=[
 ['Compare equality with a total below the current minimum.',or('normal',[2,8]),or('normal',[2,7]),C,J,'current exact'],
 ['严格策略比较三项总额十与十一。',or('strict',[1,4,5]),or('strict',[1,4,6]),J,C,'strict exact'],
 ['The current and hypothetical rules can disagree for a split amount.',or('normal',[8,2]),or('strict',[8,2]),C,J,'policy contrast'],
 ['当前规则下总额八与十三需分别核验。',or('normal',[3,5]),or('normal',[3,10]),J,C,'current range'],
 ['A hypothetical scenario remains hypothetical for larger amounts.',or('strict',[9,4]),or('strict',[9,8]),C,C,'hypothetical high'],
 ['严格假设规则比较八与十二。',or('strict',[2,6]),or('strict',[2,10]),J,C,'hypothetical below'],
 ['A missing policy cannot establish eligibility for multiple large items.',or(null,[40,20]),or('normal',[40,20]),U,C,'missing high'],
 ['缺少政策来源与总额低于已核定门槛分别交接。',or(null,[1,3]),or('strict',[1,3]),U,J,'missing vs reject'],
 ['Different compositions of an eleven-unit total pass the current rule.',or('normal',[1,2,8]),or('normal',[5,6]),C,C,'composition equal'],
 ['项目数相同但总额不同，应依据总额。',or('normal',[2,2,2]),or('normal',[4,4,4]),J,C,'composition different'],
 ['Two zero components and low positive total both fail.',or('normal',[0,0]),or('normal',[0,7]),J,J,'low totals'],
 ['严格规则下零金额项目不会改变求和。',or('strict',[0,4,6]),or('strict',[0,4,7]),J,C,'zero components'],
 ['Current and hypothetical outcomes both pass for a verified total of fifteen.',or('normal',[7,8]),or('strict',[7,8]),C,C,'both pass'],
 ['高额订单的假设规则与当前规则不自动授权。',or('normal',[30,40]),or('strict',[30,40]),C,C,'large total'],
 ['Strict policy rejects a split exact normal minimum.',or('strict',[2,2,6]),or('normal',[2,2,6]),J,C,'reverse contrast'],
 ['两种政策下总额七均不足。',or('normal',[1,6]),or('strict',[1,6]),J,J,'both reject'],
 ['Meeting a threshold establishes eligibility only.',or('normal',[1,1,8]),or('normal',[1,1,9]),C,C,'approval boundary'],
 ['假设政策满足与不满足均不执行订单。',or('strict',[7,4,0]),or('strict',[7,3,0]),C,J,'strict boundary'],
 ['Distinguish absent policy evidence from rejected current-rule result.',or(null,[2,2]),or('normal',[2,2]),U,J,'finance handoff'],
 ['交接时明确未取得规则与假设规则可行的区别。',or(null,[5,8]),or('strict',[5,8]),U,C,'review handoff']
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
  const f=plan.splits.train.families[i+20];
  const [question,a,b,sa,sb,mechanism]=domain==='inventory-fulfillment'?[s[0],s[1],s[2],s[5],s[6],s[7]]:s;
  for(const [j,request,status] of [[0,a,sa],[1,b,sb]]){
   const id=f.id+'-'+f.variants[j];const row={id,family:f.id,split:'train',stratum:f.stratum,language:f.language,lineage:f.lineage,scopeId:plan.scopeId,hostScope:'fixture',task:{question,language:f.language,request:JSON.parse(JSON.stringify(request))}};
   const world=domain==='inventory-fulfillment'?s[3+j]:{};
   inputs.push(row);worlds[id]=world;
   const ref={id,family:f.id,expectedStatus:status,mechanism,authority:'NONE',referenceStatus:'IMPLEMENTER_CANDIDATE_NOT_SEALED'};
   if(status===C&&domain==='workshop-planning'){ref.expectedMakespan=oracle(request.tasks,request.policy);assert(ref.expectedMakespan!==null)}
   if(status===C&&domain==='inventory-fulfillment'){ref.expectedStock=world.stock;ref.expectedShortage=Math.max(0,request.quantity-world.stock);ref.expectedPartial=Math.min(request.quantity,world.stock)}
   if(status===C&&domain==='commercial-order'){ref.expectedTotal=request.amounts.reduce((n,x)=>n+x,0);ref.expectedPolicyId=request.policy==='normal'?'order-policy-allow':'order-policy-strict'}
   refs.push(ref);
  }
 }
 const old=read(dir,'pilot-01-inputs.json'),oldRefs=read(dir,'pilot-01-references.json'),oldWorlds=read(dir,'pilot-01-host-worlds.json');
 const all=[...old,...inputs],allWorlds={...oldWorlds,...worlds};const inspection=inspect(plan,all,[...oldRefs,...refs],allWorlds);assert.equal(inspection.cases,80);
 const groups=new Map();for(let i=0;i<all.length;i+=2){const a=all[i],b=all[i+1],k=digest([digest([a.task.request,allWorlds[a.id]]),digest([b.task.request,allWorlds[b.id]])].sort());if(!groups.has(k))groups.set(k,[]);groups.get(k).push(a.family)}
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
 for(const [n,v] of [['pilot-02-inputs.json',inputs],['pilot-02-references.json',refs],['pilot-02-host-worlds.json',worlds],['pilot-02-native-check.json',receipt]])write(dir,n,v);
 reports.push({domain,cases:inputs.length,families:20,native:actual.length,solver:receipt.actualSolverCalls,pairCollisions:pairCollisions.length});
}
console.log(JSON.stringify(reports));
