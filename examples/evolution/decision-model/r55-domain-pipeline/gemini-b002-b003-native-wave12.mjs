import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {SQLiteDatabaseElement,StandardWorkflowSession,JsonReader,CliElement} from '@kaicreator/domain-harness';
import {AirQualityElement} from '../../../native-domain-app/intent/air-quality.ts';
import {WaterHardnessElement} from '../../../native-domain-app/combined/water-hardness.ts';
import {BookCatalogElement} from '../../../native-domain-app/combined/book-catalog.ts';
import {readCatalogStock} from '../../../native-domain-app/combined/catalog-reasoning.ts';
import {InventoryAuthority} from '../../../native-domain-app/action/authority.ts';
import {OrderPolicyElement} from '../../../native-domain-app/packages/business.mjs';
import {WorkshopElement,SolverElement,validateSchedule} from '../../../qualification/workshop/plan.ts';
import {normalize,digest} from './pipeline.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex'),read=p=>JSON.parse(fs.readFileSync(p,'utf8'));
const root=process.argv[2],batch=process.argv[3];assert(['b002','b003'].includes(batch));
const intake=batch==='b002'?read(new URL('gemini-current-delivery-receipt.json',import.meta.url)):read(new URL('gemini-b003-intake-receipt.json',import.meta.url));
const rootSHA256=batch==='b002'?intake.roots['BATCH-002'].manifest.sha256:intake.root.sha256,domainIntake=batch==='b002'?intake.results['BATCH-002']:intake.domains;
assert.equal(sha(fs.readFileSync(join(root,'manifest.json'))),rootSHA256);
const limits={maxCalls:10,maxSteps:20,maxDepth:2},rev='isbn13-2026-11-24',waterRev='usgs-hardness-2026-11-24',unit='mg/L as CaCO3';
const policies={normal:new URL('../../../native-domain-app/data/order-policy.json',import.meta.url),strict:new URL('../../../native-domain-app/data/order-policy-strict.json',import.meta.url)};
const python=process.env.DH_PYTHON;assert(python);
const solver=new SolverElement(new CliElement(12000),python,[new URL('../../../qualification/workshop/solver.py',import.meta.url).pathname]);
function oracle(ts,p){
 const pending=[...ts],sorted=[];while(pending.length){const i=pending.findIndex(t=>t.after.every(a=>sorted.some(q=>q.id===a)));assert(i>=0);sorted.push(pending.splice(i,1)[0])}
 let best=Infinity;const occupied=new Set(),starts={};
 function visit(i,max){if(max>=best)return;if(i===sorted.length){best=max;return}const t=sorted[i],earliest=Math.max(0,...t.after.map(a=>starts[a]+ts.find(q=>q.id===a).duration));for(let s=earliest;s+t.duration<=p.horizon;s++){const slots=Array.from({length:t.duration},(_,k)=>s+k);if(slots.some(k=>occupied.has(t.machine+':'+k)||(p.closed[t.machine]??[]).includes(k)))continue;slots.forEach(k=>occupied.add(t.machine+':'+k));starts[t.id]=s;visit(i+1,Math.max(max,s+t.duration));slots.forEach(k=>occupied.delete(t.machine+':'+k));delete starts[t.id]}}
 visit(0,0);return Number.isFinite(best)?best:null;
}
const domains=['air-quality','water-hardness','commercial-order','inventory-fulfillment','workshop-planning'];
const results=[];
for(const domain of domains){
 const p=join(root,domain),i=domainIntake.find(x=>x.domain===domain).structural;assert.equal(i.status,'QUARANTINE_PENDING_NATIVE_AND_SEMANTIC_REVIEW');
 const bytes=fs.readFileSync(join(p,'manifest.json'));assert.equal(sha(bytes),i.manifestSHA256);const m=JSON.parse(bytes),files=Array.isArray(m.files)?Object.fromEntries(m.files.map(x=>[x.path,x])):m.files,hasWorld=Object.hasOwn(files,'host-worlds.json');
 for(const n of ['inputs.json','references.json',...(hasWorld?['host-worlds.json']:[])]){const b=fs.readFileSync(join(p,n));assert.equal(sha(b),files[n].sha256);assert.equal(b.length,files[n].bytes)}
 const rows=read(join(p,'inputs.json')),refs=new Map(read(join(p,'references.json')).map(r=>[r.id,r])),worlds=hasWorld?read(join(p,'host-worlds.json')):{};
 assert.equal(rows.length,500);assert.deepEqual(rows.map(x=>x.id).sort(),i.candidateIds);
 const outcomes=[],beforeSolver=solver.calls;
 for(const row of rows){
  assert.equal(row.split,'train');const ref=refs.get(row.id),q=row.task.request,w=worlds[row.id]??null,before=digest([q,w]);
  let result,facts=null,actual=false,sourceUnchanged=false,error=null,extra=null,db,owner,tmp,reasonCovered=true;
  try{
   if(domain==='air-quality'){
    assert.equal(row.hostScope,'fixture-station');const native=await new AirQualityElement(row.hostScope).run(q,limits);result=native.outcome??native;actual=true;facts=normalize(domain,row,native).facts??null;sourceUnchanged=true;
   }else if(domain==='water-hardness'){
    assert.equal(row.hostScope,'net');assert(w&&Array.isArray(w.samples)&&w.samples.length<=64&&Array.isArray(w.edges)&&w.edges.length<=64&&typeof w.network==='string');
    tmp=fs.mkdtempSync(join(tmpdir(),'dh-r55-water-'));db=new SQLiteDatabaseElement(join(tmp,'water.sqlite'));
    db.transaction(tx=>{tx.run('CREATE TABLE samples (network TEXT,revision TEXT,id TEXT,hardness INTEGER,temperature INTEGER,day INTEGER,unit TEXT)',[]);tx.run('CREATE TABLE water_links (network TEXT,revision TEXT,upstream TEXT,downstream TEXT,relation TEXT)',[]);for(const r of w.samples){assert(Array.isArray(r)&&r.length===4);tx.run('INSERT INTO samples VALUES (?,?,?,?,?,?,?)',[w.network,waterRev,...r,unit])}for(const e of w.edges){assert(Array.isArray(e)&&e.length===2);tx.run('INSERT INTO water_links VALUES (?,?,?,?,?)',[w.network,waterRev,...e,'flows-to'])}});
    const snap=()=>[db.select('SELECT * FROM samples ORDER BY rowid',[],64),db.select('SELECT * FROM water_links ORDER BY rowid',[],64)],initial=digest(snap());
    result=await new WaterHardnessElement(db,'net').classify(q,limits);actual=true;sourceUnchanged=digest(snap())===initial;
    if(result.status==='COMPLETE'){facts=structuredClone(result.value);facts.downstream.sort()}
   }else if(domain==='commercial-order'){
    assert.equal(row.hostScope,'fixture');assert(w&&Object.keys(w).length===0);assert(q.policy===null||typeof q.policy==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(q.policy));assert(Array.isArray(q.amounts)&&q.amounts.length<=64&&q.amounts.every(x=>Number.isSafeInteger(x)&&x>=0)&&Number.isSafeInteger(q.amounts.reduce((a,b)=>a+b,0)));
    result=await new StandardWorkflowSession({maxCalls:3,maxSteps:8,maxDepth:1}).run(async root=>{let rule=null;if(q.policy&&Object.hasOwn(policies,q.policy)){const parsed=await root.invoke(()=>new JsonReader().read(fs.readFileSync(policies[q.policy],'utf8')));assert.equal(parsed.status,'COMPLETE');assert.equal(parsed.value.kind,'SUCCEEDED');rule=parsed.value.value}return root.invokeOutcome(()=>new OrderPolicyElement().evaluate(rule,q.amounts))});actual=true;sourceUnchanged=true;
    if(result.status==='COMPLETE'){assert(!Object.hasOwn(result.value,'approved'));facts={expectedTotal:result.value.total,expectedPolicyId:result.value.policyId}}
   }else if(domain==='inventory-fulfillment'){
    assert.equal(row.hostScope,'fixture');assert(w&&Number.isSafeInteger(w.stock)&&w.stock>=0&&Number.isSafeInteger(w.otherStock)&&w.otherStock>=0&&typeof w.include==='boolean'&&['PER_CALL','SESSION','PREAUTHORIZED'].includes(w.policy??'PER_CALL'));assert(typeof q.isbn==='string'&&q.isbn.length<=128&&Number.isSafeInteger(q.quantity)&&q.quantity>=1);
    tmp=fs.mkdtempSync(join(tmpdir(),'dh-r55-stock-'));db=new SQLiteDatabaseElement(join(tmp,'catalog.sqlite'));owner=new InventoryAuthority(join(tmp,'stock.sqlite'));owner.initialize();
    const resource='fixture:target',items=[[q.isbn,resource,780],['9780131103627','fixture:comparison',690]].filter((x,j,a)=>j===0||x[0]!==a[0][0]);
    if(w.include)owner.seed('fixture',resource,w.stock,w.policy??'PER_CALL');owner.seed('other',resource,w.otherStock,'PREAUTHORIZED');
    db.transaction(tx=>{tx.run('CREATE TABLE books (tenant TEXT, revision TEXT, isbn TEXT, resource TEXT, price INTEGER, pages INTEGER, width INTEGER)',[]);tx.run('CREATE TABLE editions (tenant TEXT, revision TEXT, newer TEXT, older TEXT, relation TEXT)',[]);for(const [isbn,res,price] of items)tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['fixture',rev,isbn,res,price,100,20])});
    const snap=()=>[owner.inspect('fixture',resource),owner.inspect('other',resource),db.select('SELECT * FROM books ORDER BY rowid',[],32)],initial=digest(snap());
    result=await readCatalogStock(new BookCatalogElement(db,'fixture'),q.isbn,q.revision,r=>owner.inspect('fixture',r));actual=true;sourceUnchanged=initial===digest(snap());
    if(result.status==='COMPLETE'){assert.equal(result.value.version,0);assert.equal(result.value.isbn,q.isbn);assert.equal(result.value.resource,resource);facts={expectedStock:result.value.stock,expectedShortage:Math.max(0,q.quantity-result.value.stock),expectedPartial:Math.min(q.quantity,result.value.stock)}}
   }else{
    assert.equal(row.hostScope,'fixture');assert(w&&Object.keys(w).length===0);assert(Array.isArray(q.tasks)&&q.tasks.length<=12&&q.policy&&q.limits&&Object.values(q.limits).every(x=>Number.isSafeInteger(x)&&x<=100));
    result=await new WorkshopElement(solver,q.policy).run(q.tasks,q.limits);actual=true;sourceUnchanged=true;
    if(result.status==='COMPLETE'){assert(validateSchedule(q.tasks,q.policy,result.value.starts,result.value.makespan),'INVALID_SCHEDULE');const exact=oracle(q.tasks,q.policy);assert.equal(exact,result.value.makespan,'OPTIMALITY');extra={independentMakespan:exact};facts={expectedMakespan:result.value.makespan}}
    else if(result.reason?.code==='NO_FEASIBLE_PLAN'){assert.equal(oracle(q.tasks,q.policy),null,'INFEASIBILITY');extra={independentMakespan:null}}
   }
  }catch(e){error=String(e.message??e).slice(0,300)}
  finally{db?.close();owner?.close();if(tmp)fs.rmSync(tmp,{recursive:true,force:true})}
  sourceUnchanged=sourceUnchanged&&digest([q,w])===before;
  let comparison='EXECUTION_ERROR';
  if(actual&&!error){
   if(!sourceUnchanged)comparison='SOURCE_MUTATION';
   else if(result.status!==ref.expectedStatus)comparison='STATUS_MISMATCH';
   else if(result.status==='COMPLETE'){
    if(['air-quality','water-hardness'].includes(domain))comparison=ref.expectedFacts&&digest(facts)===digest(ref.expectedFacts)&&facts?.category===ref.expectedCategory?'MATCH':'FACT_MISMATCH';
    else comparison=facts&&Object.entries(facts).every(([k,v])=>Object.hasOwn(ref,k)&&digest(v)===digest(ref[k]))?'MATCH':'FACT_MISMATCH';
   }else if(Object.hasOwn(result,'value')||!result.reason?.code)comparison='REASON_MISMATCH';
   else if(!Object.hasOwn(ref,'expectedReason')){comparison='STATUS_MATCH_REFERENCE_REASON_MISSING';reasonCovered=false}
   else comparison=result.reason.code===ref.expectedReason?'MATCH':'REASON_MISMATCH';
  }
  outcomes.push({id:row.id,family:row.family,caseDigest:digest(row),referenceDigest:digest(ref),worldDigest:digest(w),comparison,actual,sourceUnchanged,reasonCovered,actualResult:result??null,facts,error,extra,...(comparison!=='MATCH'?{expected:ref}:{})});
 }
 const counts=Object.fromEntries([...new Set(outcomes.map(x=>x.comparison))].map(k=>[k,outcomes.filter(x=>x.comparison===k).length]));
 const families=new Map();for(const x of outcomes){if(!families.has(x.family))families.set(x.family,[]);families.get(x.family).push(x)}
 const passedFamilies=[...families.values()].filter(xs=>xs.length===2&&xs.every(x=>x.comparison==='MATCH')).length;
 const receipt={schema:'dh-r55-gemini-native-replay/v1',batch,rootSHA256,domain,status:'QUARANTINED_NATIVE_REPLAY_NOT_SEALED',manifestSHA256:i.manifestSHA256,cases:rows.length,actualWorkflowExecutions:outcomes.filter(x=>x.actual).length,counts,passedFamilies,heldFamilies:families.size-passedFamilies,sourceUnchanged:outcomes.filter(x=>x.sourceUnchanged).length,solverCalls:solver.calls-beforeSolver,authority:'NONE',admitted:0,modelCalls:0,heldout:'NOT_READ',outcomes};
 fs.writeFileSync(new URL('gemini-'+batch+'-native-'+domain+'.json',import.meta.url),JSON.stringify(receipt,null,2)+'\n');results.push({domain,cases:500,actual:receipt.actualWorkflowExecutions,counts,passedFamilies,heldFamilies:receipt.heldFamilies,sourceUnchanged:receipt.sourceUnchanged,solverCalls:receipt.solverCalls});console.log(JSON.stringify(results.at(-1)));
}
fs.writeFileSync(new URL('gemini-'+batch+'-native-wave12-summary.json',import.meta.url),JSON.stringify({schema:'dh-r55-gemini-native-summary/v1',status:'ACTUAL_NATIVE_REPLAY_NOT_SEALED',batch,rootSHA256,results,admitted:0,dispatch:false,modelCalls:0,heldout:'NOT_READ'},null,2)+'\n');
