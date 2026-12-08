import assert from 'node:assert/strict';
import fs from 'node:fs';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {SQLiteDatabaseElement,StandardWorkflowSession,JsonReader,CliElement} from '@kaicreator/domain-harness';
import {BookCatalogElement} from '../../../native-domain-app/combined/book-catalog.ts';
import {readCatalogStock} from '../../../native-domain-app/combined/catalog-reasoning.ts';
import {InventoryAuthority} from '../../../native-domain-app/action/authority.ts';
import {OrderPolicyElement} from '../../../native-domain-app/packages/business.mjs';
import {baseline,downtime,WorkshopElement,SolverElement,validateSchedule} from '../../../qualification/workshop/plan.ts';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
const report={schema:'dh-r55-next-three-domains-native-preflight/v1',status:'TECHNICAL_ONLY_NOT_D01_ADMISSION',modelCalls:0,heldout:'NOT_READ',domains:{}};
const dir=mkdtempSync(join(tmpdir(),'dh-r55-more-domains-'));let db,owner;
try{
 db=new SQLiteDatabaseElement(join(dir,'catalog.sqlite'));
 owner=new InventoryAuthority(join(dir,'inventory.sqlite'));owner.initialize();owner.seed('fixture','fixture:A',5,'PER_CALL');owner.seed('fixture','fixture:B',0,'SESSION');owner.seed('other','fixture:A',99,'PREAUTHORIZED');
 const revision='isbn13-2026-11-24';
 db.transaction(tx=>{
 tx.run('CREATE TABLE books (tenant TEXT, revision TEXT, isbn TEXT, resource TEXT, price INTEGER, pages INTEGER, width INTEGER)',[]);
 tx.run('CREATE TABLE editions (tenant TEXT, revision TEXT, newer TEXT, older TEXT, relation TEXT)',[]);
 for(const [isbn,res,price] of [['9780306406157','fixture:A',780],['9780131103627','fixture:B',690],['9781861972712','fixture:C',990]])tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['fixture',revision,isbn,res,price,100,20]);
 });
 const snapshot=()=>[owner.inspect('fixture','fixture:A'),owner.inspect('fixture','fixture:B'),owner.inspect('other','fixture:A')];
 const before=snapshot(),catalog=new BookCatalogElement(db,'fixture'),rows=[];
 for(const [id,isbn,rev,status,stock] of [['available','9780306406157',revision,'COMPLETE',5],['zero-stock','9780131103627',revision,'COMPLETE',0],['unknown-stock','9781861972712',revision,'UNKNOWN'],['invalid-isbn','9780306406158',revision,'REJECT'],['stale-revision','9780306406157','old','UNKNOWN'],['foreign-catalog','9780140328721',revision,'UNKNOWN']]){
 const result=await readCatalogStock(catalog,isbn,rev,res=>owner.inspect('fixture',res));assert.equal(result.status,status,id);if(status==='COMPLETE'){assert.equal(result.value.stock,stock);assert.equal(result.value.version,0)}
 assert.deepEqual(snapshot(),before);rows.push({id,isbn,revision:rev,result});
 }
 report.domains.inventory={actualWorkflowExecutions:rows.length,rows,sourceUnchanged:true,authority:'NONE',boundary:'trusted owner local inspection only; no model-facing credentials, reserve, grant or finalize; stock evidence not permission'};
}finally{db?.close();owner?.close();rmSync(dir,{recursive:true,force:true})}
const order=new OrderPolicyElement(),reader=new JsonReader(),rows=[];
const policyFiles={normal:new URL('../../../native-domain-app/data/order-policy.json',import.meta.url),strict:new URL('../../../native-domain-app/data/order-policy-strict.json',import.meta.url)};
for(const [id,policy,amounts,status] of [['normal-exact','normal',[4,6],'COMPLETE'],['strict-same-amount','strict',[4,6],'REJECT'],['strict-exact','strict',[5,6],'COMPLETE'],['normal-below','normal',[4,5],'REJECT'],['normal-above','normal',[7,6],'COMPLETE'],['missing-policy',null,[10],'UNKNOWN']]){
 const result=await new StandardWorkflowSession({maxCalls:3,maxSteps:8,maxDepth:1}).run(async root=>{
 let rule=null;
 if(policy){const parsed=await root.invoke(()=>reader.read(fs.readFileSync(policyFiles[policy],'utf8')));assert.equal(parsed.status,'COMPLETE');assert.equal(parsed.value.kind,'SUCCEEDED');rule=parsed.value.value;}
 return root.invokeOutcome(()=>order.evaluate(rule,amounts));
 });
 assert.equal(result.status,status,id);
 if(status==='COMPLETE'){assert.equal(result.value.total,amounts.reduce((a,b)=>a+b,0));assert(!Object.hasOwn(result.value,'approved'))}
 rows.push({id,policy,amounts,result,authority:'NONE',hypothetical:policy==='strict'});
}
report.domains.commercialOrder={actualWorkflowExecutions:rows.length,rows,authority:'NONE',boundary:'nonnegative integer probe inputs only; native evaluate not finalize; policy comparison hypothetical, no order changes'};
const python=process.env.DH_PYTHON;
if(python){
 const tasks=[['a','inspection',2],['a','repair',3],['a','qc',1],['b','inspection',1],['b','repair',2],['b','qc',2]].map(([order,stage,duration])=>({id:order+'-'+stage,order,stage,machine:stage,duration,after:stage==='inspection'?[]:[order+'-'+(stage==='repair'?'inspection':'repair')]}));
 const script=new URL('../../../qualification/workshop/solver.py',import.meta.url).pathname,solver=new SolverElement(new CliElement(12000),python,[script]),limits={maxCalls:4,maxSteps:8,maxDepth:2},work=[];
 for(const [id,ts,p,l,status] of [['baseline',tasks,baseline,limits,'COMPLETE'],['downtime',tasks,downtime,limits,'COMPLETE'],['infeasible',tasks,{...baseline,horizon:8,closed:{repair:[0,1,2,3,4,5,6,7]}},limits,'REJECT'],['missing',[],baseline,limits,'ASK'],['cycle',tasks.map((t,i)=>i===0?{...t,after:['a-qc']}:t),baseline,limits,'REJECT'],['missing-predecessor',tasks.map((t,i)=>i===0?{...t,after:['absent']}:t),baseline,limits,'UNKNOWN'],['budget',tasks,baseline,{...limits,maxCalls:3},'FAILED']]){
 const before=digest(ts),result=await new WorkshopElement(solver,p).run(ts,l);assert.equal(result.status,status,id);assert.equal(digest(ts),before);
 if(status==='COMPLETE')assert(validateSchedule(ts,p,result.value.starts,result.value.makespan));
 work.push({id,result});
 }
 assert.equal(solver.calls,3);assert(work[1].result.value.makespan>work[0].result.value.makespan);
 report.domains.workshop={actualWorkflowExecutions:work.length,actualSolverCalls:solver.calls,rows:work,authority:'NONE',boundary:'synthetic scheduling recommendation, actual SciPy MILP, native schedule validation, no production dispatch'};
}else report.domains.workshop={status:'BLOCKED_PYTHON_DEPENDENCY',actualWorkflowExecutions:0};
console.log(JSON.stringify(report,null,2));
