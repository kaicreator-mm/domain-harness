/** #1841 E02/E03/E05/E06 research, actual Catalog Consumer with isolated synthetic business data.
 * Faults are intentional interventions; no production asset, permission or Effect is modified.
 * No commercial provider or formal-tools invocation is claimed by this script.
 */
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { StandardWorkflowSession } from '@kaicreator/domain-harness';
import type { StandardWorkflowOutcome, NativeWorkflowContext } from '@kaicreator/domain-harness';
import { openCatalogDemo, demoIsbn, demoOlder, demoRevision } from './catalog-demo-environment.js';
import type { BookRequest, Plan } from './book-catalog.js';

const env = await openCatalogDemo();
const {catalog,database,owner}=env;
const limits={maxCalls:30,maxSteps:60,maxDepth:6};
const price=1200, budgetCents=4000;
const request={isbn:demoIsbn,revision:demoRevision,quantity:3,budgetCents};
const ok=<T>(value:T):StandardWorkflowOutcome<T>=>({status:'COMPLETE',value});
const hash=(value:unknown)=>createHash('sha256').update(JSON.stringify(value)).digest('hex');
const summarize=(result:StandardWorkflowOutcome<Plan>)=>result.status==='COMPLETE'
  ? {status:result.status,quantity:result.value.quantity,totalCents:result.value.totalCents}
  : {status:result.status,reason:result.reason.code};
const expected=(quantity:number,unit:number)=>unit*quantity>budgetCents
  ? {status:'REJECT',reason:'BOOK_OVER_BUDGET'}
  : {status:'COMPLETE',quantity,totalCents:unit*quantity};
const updatePrice=(p:number)=>database.transaction(tx=>tx.run('UPDATE books SET price=? WHERE tenant=? AND isbn=?',[p,'shop-a',demoIsbn]));
const matches=(a:unknown,b:unknown)=>JSON.stringify(a)===JSON.stringify(b);
const evidence:Record<string,unknown>={schema:'dh-evolution-research/0.1',head:process.env.CI_COMMIT_SHA??'UNKNOWN',synthetic:true,liveProvider:false};
try {
  // Independent fixture authority: original sealed scenario prices 1200 / 1000,
  // not a second read of the same corrupted catalog. The oracle is arithmetic.
  const control=await catalog.plan(request,limits);
  assert.deepEqual(summarize(control),expected(3,price));
  const omitted=await catalog.plan({isbn:demoIsbn,quantity:3,budgetCents},limits);
  const wrongRule=await catalog.plan({...request,revision:'wrong-rule-revision'},limits);
  assert.deepEqual(summarize(omitted),{status:'ASK',reason:'BOOK_INPUT_REQUIRED'});
  assert.deepEqual(summarize(wrongRule),{status:'UNKNOWN',reason:'ISBN_RULE_UNRESOLVED'});
  database.transaction(tx=>tx.run('DELETE FROM books WHERE tenant=? AND isbn=?',['shop-a',demoIsbn]));
  const missing=await catalog.plan(request,limits);
  assert.deepEqual(summarize(missing),{status:'UNKNOWN',reason:'BOOK_CATALOG_UNRESOLVED'});
  database.transaction(tx=>tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['shop-a',demoRevision,demoIsbn,'book-a',price,200,140]));
  const restored=await catalog.plan(request,limits);
  assert.deepEqual(summarize(restored),expected(3,price));
  evidence.e02={
    control:summarize(control),missingContext:summarize(omitted),wrongRuleSelection:summarize(wrongRule),
    missingKnowledge:summarize(missing),restored:summarize(restored),
    causalScope:'controlled synthetic data/selection intervention; Prompt and live Model semantic quality NOT_RUN',
    distinction:'the same input with restored source succeeds; an omitted revision and a wrong revision have different observed failures'
  };

  type Fault='none'|'parent'|'child'|'current';
  type Stage=Readonly<{role:string;runId:string;scopeId:string;quantity:number;totalCents?:number}>;
  async function layered(fault:Fault){
    const stages:Stage[]=[];
    const stage=(root:NativeWorkflowContext,role:string,quantity:number,totalCents?:number)=>{
      stages.push({role,runId:root.runId,scopeId:root.scopeId,quantity,...(totalCents===undefined?{}:{totalCents})});
    };
    const session=new StandardWorkflowSession(limits,{
      knowledge:{maxItems:16,equal:(_k,l,r)=>Object.is(l,r),current:()=>({epoch:0,context:{scope:'catalog-evolution',revisions:new Map<string,string>()}})},
      current:()=>true,executionFlow:{maxRecords:200},
      limits:{maxWork:50_000_000,maxActiveMs:90_000,maxSettlementMs:2000,maxNoProgress:6,maxEvents:200,maxActiveScopes:16},
    });
    const result=await session.run(async root=>{
      stage(root,'parent-received',request.quantity);
      const passed={...request,quantity:fault==='parent'?2:request.quantity};
      stage(root,'parent-transmitted',passed.quantity);
      const planned=await root.child(2,async child=>{
        stage(child,'child-received',passed.quantity);
        const actual=await catalog.planIn(child,passed);
        if(actual.status!=='COMPLETE')return actual;
        stage(child,'child-computed',actual.value.quantity,actual.value.totalCents);
        return child.invokeOutcome(()=>{
          const candidate=fault==='child'?{...actual.value,totalCents:actual.value.totalCents-1200}:actual.value;
          stage(child,'child-returned',candidate.quantity,candidate.totalCents);
          return ok(candidate);
        });
      });
      if(planned.status!=='COMPLETE')return planned;
      return root.invokeOutcome(()=>{
        const candidate=fault==='current'?{...planned.value,totalCents:planned.value.totalCents-1200}:planned.value;
        stage(root,'current-returned',candidate.quantity,candidate.totalCents);
        return ok(candidate);
      });
    },{goal:'current catalog plan',requiredKnowledge:[],terminalReads:0,validate:plan=>{
      const v=catalog.verifyCurrent(request,plan);
      return v.status==='COMPLETE'?ok(undefined):v;
    }});
    const flow=session.executionFlow();
    assert.equal(flow.status,'complete');
    assert.ok(stages.every(s=>flow!.records.some(r=>r.runId===s.runId&&r.scopeId===s.scopeId)));
    const parent=stages.find(s=>s.role==='parent-transmitted')!;
    const childInput=stages.find(s=>s.role==='child-received')!;
    const child=stages.find(s=>s.role==='child-returned')!;
    const current=stages.find(s=>s.role==='current-returned')!;
    assert.ok(flow.records.some(r=>r.scopeId===child.scopeId&&r.parentScopeId===parent.scopeId));
    assert.equal(parent.quantity,childInput.quantity);
    const diagnosed=parent.quantity!==request.quantity?'parent':
      child.totalCents!==child.quantity*price?'child':
      current.totalCents!==child.totalCents?'current':'none';
    assert.equal(diagnosed,fault);
    if(fault==='none')assert.deepEqual(summarize(result),expected(3,price));
    else assert.notEqual(result.status,'COMPLETE');
    return {fault,diagnosed,result:summarize(result),stages,recordCount:flow.records.length,flowDigest:hash(flow.records)};
  }
  const hierarchy=[];
  for(const fault of ['none','parent','child','current'] as const)hierarchy.push(await layered(fault));
  evidence.e03=hierarchy;

  // A candidate data repair has a genuine business effect: an independent reference
  // disagrees with the corrupted catalog even when its internal current-state guard passes.
  const cases=[{isbn:demoIsbn,quantity:1,unit:1200},{isbn:demoIsbn,quantity:2,unit:1200},
    {isbn:demoIsbn,quantity:3,unit:1200},{isbn:demoIsbn,quantity:4,unit:1200},{isbn:demoOlder,quantity:2,unit:1000}];
  async function replay(){
    const rows=[];
    for(const c of cases){
      const input={isbn:c.isbn,quantity:c.quantity,revision:demoRevision,budgetCents};
      const result=await catalog.plan(input,limits);
      const actual=summarize(result), reference=expected(c.quantity,c.unit);
      rows.push({case:c.isbn===demoIsbn?'book-a':'book-b',quantity:c.quantity,reference,actual,pass:matches(actual,reference),
        guard:result.status==='COMPLETE'?catalog.verifyCurrent(input,result.value).status:'NOT_APPLICABLE'});
    }
    return rows;
  }
  updatePrice(800);
  const before=await replay();
  assert.equal(before.filter(x=>x.pass).length,1);
  assert.ok(before.slice(0,4).every(x=>!x.pass&&x.guard==='COMPLETE'));
  // Rejected alternative: lowering/raising the budget cannot repair a wrong unit price.
  const wrongCandidate=await catalog.plan({...request,budgetCents:5000},limits);
  assert.notDeepEqual(summarize(wrongCandidate),expected(3,price));
  updatePrice(price);
  const after=await replay();
  assert.equal(after.filter(x=>x.pass).length,cases.length);
  const invalid=await catalog.plan({...request,isbn:'9780306406158'},limits);
  assert.deepEqual(summarize(invalid),{status:'REJECT',reason:'ISBN_CHECK_DIGIT'});
  assert.deepEqual(owner.inspect('shop-a','book-a'),{stock:5,version:0,effects:0});
  evidence.e06={candidate:'restore wrong unit-price asset from independent fixture authority',before,after,
    candidateRejected:summarize(wrongCandidate),independentControl:summarize(invalid),actualEffects:0,
    beforeCorrect:before.filter(x=>x.pass).length,afterCorrect:after.filter(x=>x.pass).length,total:cases.length,
    adoption:'ISOLATED_RESEARCH_ONLY'};

  // Research-only exact-reuse policy. It is deliberately not a new SDK cache or
  // proof of cross-task durable Memory. Current domain Guard remains mandatory.
  const plan=await catalog.plan(request,limits);
  assert.equal(plan.status,'COMPLETE');
  if(plan.status!=='COMPLETE')throw Error('REUSE_SOURCE_UNAVAILABLE');
  const key=(r:BookRequest,pin:string,principal:string)=>hash({r,pin,principal});
  const pin='catalog-fixture-r1';
  const exactKey=key(request,pin,'alice');
  const count=catalog.handled;
  const reuse=(r:BookRequest,revision:string,principal:string)=>{
    if(key(r,revision,principal)!==exactKey)return 'MISS';
    return catalog.verifyCurrent(r,plan.value).status==='COMPLETE'?'HIT':'REJECT_CURRENT_GUARD';
  };
  assert.equal(reuse(request,pin,'alice'),'HIT');
  assert.equal(catalog.handled,count);
  assert.equal(reuse(request,'catalog-fixture-r2','alice'),'MISS');
  assert.equal(reuse(request,pin,'other'),'MISS');
  updatePrice(1300);
  assert.equal(reuse(request,pin,'alice'),'REJECT_CURRENT_GUARD');
  updatePrice(price);
  const repeated=before.filter(x=>x.case==='book-a'&&!x.pass);
  assert.equal(repeated.length,4);
  evidence.e05={
    repeatPattern:{rootCause:'Knowledge.price@book-a',occurrences:repeated.length,commonAsset:true,source:'E06 matched observations'},
    differentCauses:['E02 revision omission','E03 parent transfer','valid budget rejection'],
    exactReuse:{sameKey:'HIT',changedPin:'MISS',changedPrincipal:'MISS',changedFacts:'REJECT_CURRENT_GUARD',additionalPlanningCalls:catalog.handled-count},
    limits:'App-side research policy only; durable Memory exact-reuse and commercial LLM call savings NOT_RUN'
  };
  // This simple integer claim can be checked by deterministic arithmetic or an SMT solver.
  // The exact formal-tools executor must be separately qualified; do not label this formal proof.
  const claim={quantity:3,unitPrice:1200,observed:2400,budget:4000};
  assert.equal(claim.quantity*claim.unitPrice!==claim.observed,true);
  evidence.e04={claim,deterministicResult:'COUNTEREXAMPLE_TO_CANDIDATE_TOTAL',expected:3600,
    externalFormalTools:'NOT_RUN_BY_THIS_SCRIPT',llm:'MANUAL_CONVERSATION_SYNTHESIS_NOT_AUTOMATED_PROVIDER'};
  console.log(JSON.stringify({status:'PASS_SCOPED_EVOLUTION_RESEARCH',...evidence}));
} finally {await env.close();}
