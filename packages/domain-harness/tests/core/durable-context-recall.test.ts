import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { ClientWorkflowStoreElement, DurableRebindManifest, defaultDurableStoreLimits, selectMemoryContext, compactMemoryContext, validateMemoryArtifact, assembleMemoryModelRequest, ModelElement, generateMemoryModel } from '../../src/index.js';
import type { ContextProjection, PreparedMemoryModelRequest, MemorySelection, ModelRequest, ModelTurn } from '../../src/index.js';
import { definitionManifestDigest } from '../../src/durable-codec.js';
import type { DurableReply, DurableValueCodec, DurableWorkflowDefinition, MemoryDomain, MemoryField, MemoryRef, MemoryScope, TrustedHostPolicy, StoreOptions } from '../../src/durable-contract.js';
import { projectMemoryFacts, currentMemoryContext, readPreparedMemoryRequest } from '../../src/workflow-memory-context.js';
import { createServer } from 'node:http';
import { once } from 'node:events';
import { DatabaseSync } from '@photostructure/sqlite';
import { SQLiteDatabaseElement } from '@kaicreator/domain-harness';
import { fileURLToPath } from 'node:url';
import { CliElement } from '@kaicreator/domain-harness';
import { baseline, downtime, SolverElement, validateTasks, validateSchedule } from '../../../../examples/qualification/workshop/plan.js';
import type { Task } from '../../../../examples/qualification/workshop/plan.js';
import { BookCatalogElement } from '../../../../examples/native-domain-app/combined/book-catalog.js';
import { assessOffers } from '../../../../examples/qualification/procurement-witness/procurement.js';
import { offers } from '../../../../examples/qualification/procurement-witness/offers.js';

const take = <T>(r: DurableReply<T>): T => { if (r.kind !== 'accepted') throw Error(r.code); return r.value; };
const accepted = <T>(value: T): DurableReply<T> => ({ kind:'accepted', value });
const denied = <T>(): DurableReply<T> => ({ kind:'rejected', code:'SCOPE_DENIED' });
const quantity: DurableValueCodec<bigint> = { id:'quantity', version:1, encode:v=>v.toString(),
  decode:v=>typeof v==='string'&&/^[1-9]\d*$/.test(v)?accepted(BigInt(v)):denied() };
const text: DurableValueCodec<string> = { id:'text', version:1, encode:v=>v, decode:v=>typeof v==='string'?accepted(v):denied() };
const scope: MemoryScope = { kind:'user', id:'buyer' };
const candidate = <T>(value:T, sourceId:string, revision='1') => ({ value, origin:'user' as const, sources:[],
  provenance:[{sourceId,revision,scope}] });
function field<T>(codec:DurableValueCodec<T>,sourceId:string):MemoryField<T> {
  return {codec,scopes:['user'],maxEntries:4,retentionMs:10000,confirm:c=>c.origin==='user'&&c.provenance[0]?.sourceId===sourceId
    ?accepted({value:c.value,confirmation:{status:'confirmed',source:c.provenance[0]}}):denied()};
}
function harness(declarations:DurableRebindManifest,limits?:StoreOptions['limits']) {
  const dir=mkdtempSync(join(tmpdir(),'dh-context-recall-'));
  let allow=true,allowShared=true;
  const policy:TrustedHostPolicy={
    authorize:r=>r.action==='memory-read'&&(!allow||r.scope.kind==='user'&&!allowShared)?denied():accepted(undefined),
    currentOwner:()=>({id:'context-test',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
    confirmContinuity:()=>denied(),trustedNow:()=>accepted({wallMs:1000,sourceId:'clock'}),
    verifyCurrentness:async()=>denied(),confirmExclusiveMaintenance:()=>accepted(undefined),confirmFormerStopped:()=>denied(),
  };
  const store=take(ClientWorkflowStoreElement.open({path:join(dir,'client.sqlite'),namespace:'context',storeId:'client',declarations,policy,...(limits===undefined?{}:{limits})},'create-new'));
  return {dir,store,allowRead:(v:boolean)=>{allow=v;},allowShared:(v:boolean)=>{allowShared=v;},close:()=>{store.close();rmSync(dir,{recursive:true,force:true});}};
}
function values(text:string): Map<string, unknown> {
  const rows=JSON.parse(text) as readonly {ref:MemoryRef;value:unknown}[];
  return new Map(rows.map(r=>[r.ref.fieldKey,r.value]));
}

// T05a 内部投影核心见证：真实共享记忆、既有权威目录与真实预算判断；不是完整原生上下文准入验收。
test('T05a core: required current typed catalog budget survives bounded optional selection',async()=>{
  const domain:MemoryDomain<{budget:bigint;note:string}>={id:'catalog-memory',pin:'v1',fields:{
    budget:field(quantity,'buyer-budget'),note:field(text,'buyer-note')}};
  const h=harness(DurableRebindManifest.declare(r=>r.memory(domain)));
  const db=new SQLiteDatabaseElement(join(h.dir,'catalog.sqlite'));
  try {
    const memory=take(h.store.memory(domain));
    const budget=take(memory.capture('budget',scope,candidate(2400n,'buyer-budget')));
    take(memory.capture('note',scope,candidate('偏好纸质书','buyer-note')));
    const page=take(memory.query('note',{scope,limit:1,maxExamined:4}));
    assert.equal(page.records.length,1);
    const note=page.records[0]!.ref;
    const limits=take(h.store.inspectLimits()).limits;
    const select=(required:readonly MemoryRef[],optional:readonly MemoryRef[],items:number,bytes:number)=>
      projectMemoryFacts(memory,domain.fields,{required,optional},items,bytes,limits);
    const only=take(select([budget],[],1,8192));
    const projected=take(select([budget],[note],2,Buffer.byteLength(only.text)));
    assert.deepEqual(projected.memory,[budget]);
    assert.deepEqual(projected.required,[budget]);
    assert.equal(projected.complete,false);
    assert.equal(projected.text,only.text);
    assert.equal(select([budget,note],[],1,8192).kind,'rejected');
    assert.equal(select([budget],[],1,2).kind,'rejected');
    assert.equal(select([budget],Array.from({length:limits.maxExaminedItems},()=>note),2,8192).kind,'rejected');
    const complete=take(select([budget],[note],2,8192));
    assert.equal(complete.complete,true);
    assert.equal(values(complete.text).get('note'),'偏好纸质书');
    const revision='isbn13-2026-11-24',isbn='9780306406157';
    db.transaction(tx=>{
      tx.run('CREATE TABLE books (tenant TEXT,revision TEXT,isbn TEXT,resource TEXT,price INTEGER,pages INTEGER,width INTEGER)',[]);
      tx.run('CREATE TABLE editions (tenant TEXT,revision TEXT,newer TEXT,older TEXT,relation TEXT)',[]);
      tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['shop',revision,isbn,'book-a',1200,200,140]);
      tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['shop',revision,'9780131103627','book-b',1000,210,145]);
      tx.run('INSERT INTO editions VALUES (?,?,?,?,?)',['shop',revision,isbn,'9780131103627','supersedes']);
    });
    const catalog=new BookCatalogElement(db,'shop');
    const quote=(p:{text:string})=>catalog.plan({isbn,quantity:2,budgetCents:Number(values(p.text).get('budget')),revision},{maxCalls:10,maxSteps:20,maxDepth:3});
    const good=await quote(projected);
    assert.equal(good.status,'COMPLETE');
    if(good.status==='COMPLETE')assert.equal(good.value.totalCents,2400);
    h.allowRead(false);
    assert.equal(select([budget],[],1,8192).kind,'rejected');
    h.allowRead(true);
    const corrected=take(memory.correct('budget',budget,candidate(2300n,'buyer-budget','2')));
    assert.equal(select([budget],[],1,8192).kind,'rejected');
    const no=await quote(take(select([corrected],[],1,8192)));
    assert.equal(no.status,'REJECT');
    assert.equal(catalog.handled,2);
  }finally{db.close();h.close();}
});

test('T05a core: real maintenance parts quote consumes required demand and service; revoked requirement refuses projection',()=>{
  const domain:MemoryDomain<{demand:bigint;service:string}>={id:'maintenance-memory',pin:'v1',fields:{
    demand:field(quantity,'repair-demand'),service:field(text,'repair-service')}};
  const h=harness(DurableRebindManifest.declare(r=>r.memory(domain)));
  try {
    const memory=take(h.store.memory(domain));
    const demand=take(memory.capture('demand',scope,candidate(6n,'repair-demand')));
    const service=take(memory.capture('service',scope,candidate('urgent','repair-service')));
    const selection={required:[demand,service],optional:[]};
    const projected=take(projectMemoryFacts(memory,domain.fields,selection,2,8192,defaultDurableStoreLimits()));
    assert.equal(projected.complete,true);assert.deepEqual(projected.required,[demand,service]);
    const v=values(projected.text);
    assert.equal(v.get('service'),'urgent');
    const quote=assessOffers(offers,Number(v.get('demand')),'urgent');
    assert.equal(quote.status,'COMPLETE');
    if(quote.status==='COMPLETE')assert.deepEqual(quote.value.assessment.recommended[0],{id:'C',packs:2,units:6,cost:950,days:1});
    take(memory.revoke(service));
    assert.equal(projectMemoryFacts(memory,domain.fields,selection,2,8192,defaultDurableStoreLimits()).kind,'rejected');
  }finally{h.close();}
});

test('T05a native: actual continuation binds multi-field local projection, rejects foreign refs and detached handles',async()=>{
  const shared:MemoryDomain<{note:string}>={id:'shared-note',pin:'v1',fields:{note:field(text,'note-source')}};
  const manifest=DurableRebindManifest.declare(r=>r.memory(shared));
  const h=harness(manifest);
  let prior:MemoryRef|undefined,afterClose:(()=>DurableReply<unknown>)|undefined;
  try{
    const management=take(h.store.memory(shared));
    const sharedNote=take(management.capture('note',scope,candidate('跨任务备注','note-source')));
    const d:DurableWorkflowDefinition<bigint,{demand:bigint;service:string;note:string},bigint,bigint,'finish'>={
      pin:{definitionId:'native-maintenance-context',version:'1',packageId:'context-fixtures',packageDigest:'a'.repeat(64),
        schemaVersion:1,codecId:quantity.id,codecVersion:1,codecManifestDigest:'0'.repeat(64)},
      input:quantity,state:quantity,output:quantity,manifest,
      memory:{demand:{...field(quantity,'demand-source'),scopes:['workflow']},
        service:{...field(text,'service-source'),scopes:['workflow']},note:{...field(text,'note-source'),scopes:['workflow']}},
      limits:{maxCalls:30,maxSteps:40,maxDepth:3},
      control:()=>({limits:{maxWork:1000000,maxActiveMs:10000,maxWallMs:15000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
        knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:7,context:{scope:'maintenance',revisions:new Map()}})},current:()=>true}),
      completion:{goal:'current maintenance quote',requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},
      initialize:v=>({next:'finish',state:v}),
      continuations:{finish:async(ctx,v)=>{
        const localScope={kind:'workflow' as const,id:ctx.root.scopeId};
        const localCandidate=<T>(value:T,sourceId:string)=>({value,origin:'user' as const,sources:[],
          provenance:[{sourceId,revision:'1',scope:localScope}]});
        const demand=take(ctx.memory.capture('demand',localScope,localCandidate(v,'demand-source')));
        const service=take(ctx.memory.capture('service',localScope,localCandidate('urgent','service-source')));
        const note=take(ctx.memory.capture('note',localScope,localCandidate('设备检修备注','note-source')));
        const selection:MemorySelection={required:[demand,service],optional:[note,sharedNote]};
        assert.equal(selectMemoryContext(ctx.root,management,2,8192,selection).kind,'rejected');
        if(prior)assert.equal(selectMemoryContext(ctx.root,ctx.memory,2,8192,{required:[prior,service],optional:[]}).kind,'rejected');
        h.allowRead(false);
        assert.equal(selectMemoryContext(ctx.root,ctx.memory,2,8192,selection).kind,'rejected');
        h.allowRead(true);
        const projection:ContextProjection=take(selectMemoryContext(ctx.root,ctx.memory,4,8192,selection));
        assert.equal(projection.current.runId,ctx.root.runId);
        assert.equal(projection.current.scopeId,ctx.root.scopeId);
        assert.equal(projection.current.stage,'finish');
        assert.equal(projection.current.goal,'current maintenance quote');
        assert.equal(projection.current.factRevision,7);
        assert.equal(projection.projectionRevision,3);
        assert.equal(projection.complete,true);
        assert.deepEqual(projection.required,[demand,service]);
        assert.deepEqual(projection.memory,[demand,service,note,sharedNote]);
        assert.equal(values(projection.text).get('note'),'跨任务备注');
        const requiredOnly=take(selectMemoryContext(ctx.root,ctx.memory,2,8192,{required:[demand,service],optional:[]}));
        const compacted=take(compactMemoryContext(ctx.root,ctx.memory,projection,Buffer.byteLength(requiredOnly.text)));
        assert.equal(compacted.text,requiredOnly.text);assert.equal(compacted.complete,false);
        assert.deepEqual(compacted.required,[demand,service]);
        assert.equal(compactMemoryContext(ctx.root,ctx.memory,{...projection},8192).kind,'rejected');
        assert.equal(compactMemoryContext(ctx.root,ctx.memory,projection,2).kind,'rejected');
        h.allowRead(false);
        assert.equal(compactMemoryContext(ctx.root,ctx.memory,projection,8192).kind,'rejected');
        h.allowRead(true);
        assert.equal(selectMemoryContext(ctx.root,ctx.memory,1,8192,selection).kind,'rejected');
        prior=demand;
        afterClose=()=>selectMemoryContext(ctx.root,ctx.memory,2,8192,selection);
        const facts=values(projection.text);
        const serviceValue=facts.get('service');
        if(serviceValue!=='urgent')throw Error('unexpected service');
        const quote=assessOffers(offers,Number(facts.get('demand')),serviceValue);
        if(quote.status!=='COMPLETE'||!quote.value.assessment.recommended[0])throw Error('missing quote');
        return {kind:'complete',outcome:{status:'COMPLETE',value:BigInt(quote.value.assessment.recommended[0].cost)}};
      }},
    };
    const definition={...d,pin:{...d.pin,codecManifestDigest:take(definitionManifestDigest(d,defaultDurableStoreLimits()))}};
    const workflow=take(h.store.bind(definition));
    for(const [key,demand,cost] of [['one',6n,950n],['two',9n,1300n]] as const){
      const started=take(await workflow.start(key,demand));
      const ended=take(await workflow.resume(started.id,started.revision));
      assert.equal(ended.phase,'SUCCEEDED');
      const result=take(workflow.readResult(started.id));
      assert.deepEqual(result.outcome,{status:'COMPLETE',value:cost});
      assert.equal(afterClose?.().kind,'rejected');
    }
  }finally{h.close();}
});

test('T05a/b native: shared-only catalog recall and correction rebuild in the actual continuation',async()=>{
  const catalogDomain:MemoryDomain<{budget:bigint}>={id:'shared-catalog',pin:'v1',fields:{budget:field(quantity,'buyer-budget')}};
  const otherDomain:MemoryDomain<{budget:string}>={id:'shared-other',pin:'v1',fields:{budget:field(text,'other-budget')}};
  const manifest=DurableRebindManifest.declare(r=>{r.memory(catalogDomain);r.memory(otherDomain);});
  const h=harness(manifest,{activeSliceMs:5000,localOperationMs:6000}),db=new SQLiteDatabaseElement(join(h.dir,'catalog.sqlite'));
  try{
    const memory=take(h.store.memory(catalogDomain)),other=take(h.store.memory(otherDomain));
    const original=take(memory.capture('budget',scope,candidate(2400n,'buyer-budget')));
    const unrelated=take(other.capture('budget',scope,candidate('unrelated','other-budget')));
    const revision='isbn13-2026-11-24',isbn='9780306406157';
    db.transaction(tx=>{
      tx.run('CREATE TABLE books (tenant TEXT,revision TEXT,isbn TEXT,resource TEXT,price INTEGER,pages INTEGER,width INTEGER)',[]);
      tx.run('CREATE TABLE editions (tenant TEXT,revision TEXT,newer TEXT,older TEXT,relation TEXT)',[]);
      tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['shop',revision,isbn,'book-a',1200,200,140]);
      tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['shop',revision,'9780131103627','book-b',1000,210,145]);
      tx.run('INSERT INTO editions VALUES (?,?,?,?,?)',['shop',revision,isbn,'9780131103627','supersedes']);
    });
    const catalog=new BookCatalogElement(db,'shop');
    const localManifest=DurableRebindManifest.declare(r=>r.memory(catalogDomain));
    const d:DurableWorkflowDefinition<bigint,Record<never,never>,bigint,bigint,'finish'>={
      pin:{definitionId:'native-shared-catalog',version:'1',packageId:'context-fixtures',packageDigest:'a'.repeat(64),
        schemaVersion:1,codecId:quantity.id,codecVersion:1,codecManifestDigest:'0'.repeat(64)},
      input:quantity,state:quantity,output:quantity,manifest:localManifest,memory:{},
      limits:{maxCalls:90,maxSteps:120,maxDepth:4},
      control:()=>({limits:{maxWork:1000000,maxActiveMs:10000,maxWallMs:15000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
        knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:1,context:{scope:'catalog',revisions:new Map()}})},current:()=>true}),
      completion:{goal:'current catalog quote',requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},
      initialize:v=>({next:'finish',state:v}),
      continuations:{finish:async(ctx)=>{
        const select=(ref:MemoryRef)=>selectMemoryContext(ctx.root,ctx.memory,1,8192,{required:[ref],optional:[]});
        assert.equal(select(unrelated).kind,'rejected');
        const before=take(select(original));
        assert.equal(before.projectionRevision,0);
        assert.equal(values(before.text).get('budget'),'2400');
        h.allowShared(false);
        assert.equal(select(original).kind,'rejected');
        h.allowShared(true);
        const quote=(p:{text:string})=>ctx.root.invokeOutcome(()=>catalog.plan({isbn,quantity:2,budgetCents:Number(values(p.text).get('budget')),revision},{maxCalls:10,maxSteps:20,maxDepth:3}));
        const good=await quote(before);
        assert.equal(good.status,'COMPLETE');
        if(good.status!=='COMPLETE')throw Error('CATALOG_UNAVAILABLE');
        assert.equal(good.value.totalCents,2400);
        assert.equal(currentMemoryContext(ctx.root,before),true);
        const request:ModelRequest={system:'Quote only current budget',input:[{role:'user',text:'Quote two books'}],tools:[],
          output:{kind:'text'},maxOutputTokens:32,requestKey:'quote',action:'initial',reason:'quote'};
        const prepared:PreparedMemoryModelRequest=take(assembleMemoryModelRequest(ctx.root,ctx.memory,request,before));
        assert.deepEqual(Object.keys(prepared),[]);
        assert.equal(readPreparedMemoryRequest(ctx.root,{...prepared} as typeof prepared),undefined);
        const captured=readPreparedMemoryRequest(ctx.root,prepared);
        assert.ok(captured?.request.system.includes(before.text));
        assert.equal(captured?.request.input[0]?.role,'user');
        assert.notEqual(captured?.request.input,request.input);
        assert.ok(Object.isFrozen(captured?.request.input));
        assert.equal(assembleMemoryModelRequest(ctx.root,ctx.memory,{...request,input:[{role:'assistant',turn:{} as ModelTurn}]},before).kind,'rejected');
        assert.equal(assembleMemoryModelRequest(ctx.root,ctx.memory,{...request,system:'x'.repeat(100000)},before).kind,'rejected');
        let credentials=0;
        const model=new ModelElement({id:'context-model',model:'test',protocol:'openai-chat',endpoint:'http://127.0.0.1:1/chat/completions',
          credential:()=>{credentials++;return 'test';},tokenField:'max_tokens',features:{tools:false,jsonSchema:false,toolsWithJsonSchema:false},
          limits:{requestBytes:8192,responseBytes:8192,maxOutputTokens:32,timeoutMs:1000}});
        assert.notEqual((await model.generate(ctx.root,request)).status,'COMPLETE');assert.equal(credentials,0);
        const artifact={id:'catalog-quote-v1',owner:{kind:'app' as const,id:'context'},runId:ctx.root.runId,occurrenceId:ctx.root.runId,
          resourceKind:'catalog',version:'v1'};
        let verified=0;
        const actualQuote=()=>{const checked=catalog.verifyCurrent({isbn,quantity:2,budgetCents:2400,revision},good.value);
          return checked.status==='COMPLETE'?accepted(BigInt(checked.value.totalCents)):denied<bigint>();};
        assert.equal(take(await validateMemoryArtifact(ctx.root,before,artifact,async()=>{verified++;return actualQuote();})),2400n);
        let corrected:MemoryRef|undefined;
        const stale=await validateMemoryArtifact(ctx.root,before,{...artifact,id:'catalog-quote-stale'},async()=>{
          verified++;corrected=take(memory.correct('budget',original,candidate(2300n,'buyer-budget','2')));return actualQuote();
        });
        assert.notEqual(stale.kind,'accepted');
        assert.equal(verified,2);
        assert.ok(corrected);
        assert.equal(currentMemoryContext(ctx.root,before),false);
        assert.equal(readPreparedMemoryRequest(ctx.root,prepared),undefined);
        assert.equal(assembleMemoryModelRequest(ctx.root,ctx.memory,request,before).kind,'rejected');
        assert.equal((await validateMemoryArtifact(ctx.root,before,artifact,async()=>{verified++;return accepted(2400n);})).kind,'rejected');
        assert.equal(verified,2);
        const sql=new DatabaseSync(join(h.dir,'client.sqlite'));
        try{assert.equal(sql.prepare('SELECT count(*) n FROM dh_artifact WHERE artifact_id=?').get('catalog-quote-stale')?.n,0);}
        finally{sql.close();}
        assert.equal(compactMemoryContext(ctx.root,ctx.memory,before,8192).kind,'rejected');
        assert.equal(select(original).kind,'rejected');
        const rebuilt=take(select(corrected));
        assert.ok(rebuilt.sharedRevision>before.sharedRevision);
        assert.equal((await quote(rebuilt)).status,'REJECT');
        take(memory.revoke(corrected));
        assert.equal(compactMemoryContext(ctx.root,ctx.memory,rebuilt,8192).kind,'rejected');
        assert.equal(select(corrected).kind,'rejected');
        return {kind:'complete',outcome:{status:'REJECT',reason:{code:'BUDGET_WITHDRAWN',message:'Current budget unavailable'}}};
      }},
    };
    const definition={...d,pin:{...d.pin,codecManifestDigest:take(definitionManifestDigest(d,defaultDurableStoreLimits()))}};
    const workflow=take(h.store.bind(definition));
    const started=take(await workflow.start('quote',2n));
    const ended=take(await workflow.resume(started.id,started.revision));
    assert.equal(ended.phase,'REJECTED');
    assert.deepEqual(take(workflow.readResult(started.id)).outcome,{status:'REJECT',reason:{code:'BUDGET_WITHDRAWN',message:'Current budget unavailable'}});
    assert.equal(catalog.handled,2);
  }finally{db.close();h.close();}
});

test('T05c: prepared root model uses ordinary workflow limits and existing two protocol transports',async()=>{
  const domain:MemoryDomain<{budget:bigint}>={id:'model-catalog',pin:'v1',fields:{budget:field(quantity,'buyer-budget')}};
  const manifest=DurableRebindManifest.declare(r=>r.memory(domain));
  const h=harness(manifest);
  const observed:{path:string;body:unknown}[]=[];
  const server=createServer((req,res)=>{
    let body='';
    req.setEncoding('utf8');req.on('data',(part:string)=>{body+=part;});
    req.on('end',()=>{
      observed.push({path:req.url??'',body:JSON.parse(body) as unknown});
      res.setHeader('content-type','application/json');
      res.end(JSON.stringify(req.url==='/messages'?{content:[{type:'text',text:'2400'}],stop_reason:'end_turn'}:
        {choices:[{message:{role:'assistant',content:'2400'},finish_reason:'stop'}]}));
    });
  });
  server.listen(0,'127.0.0.1');await once(server,'listening');
  try{
    const address=server.address();if(!address||typeof address==='string')throw Error('FIXTURE_ADDRESS');
    const ref=take(take(h.store.memory(domain)).capture('budget',scope,candidate(2400n,'buyer-budget')));
    for(const protocol of ['openai-chat','anthropic-messages'] as const){
      let credentials=0,withdraw=false;
      const model=new ModelElement({id:protocol,model:'loopback-fixture',protocol,
        endpoint:'http://127.0.0.1:'+address.port+(protocol==='openai-chat'?'/chat/completions':'/messages'),
        credential:async()=>{credentials++;if(withdraw)h.allowShared(false);return 'fixture';},
        ...(protocol==='openai-chat'?{tokenField:'max_tokens' as const}:{anthropicVersion:'2023-06-01'}),
        features:{tools:false,jsonSchema:false,toolsWithJsonSchema:false},limits:{requestBytes:8192,responseBytes:8192,maxOutputTokens:32,timeoutMs:1000}});
      const d:DurableWorkflowDefinition<bigint,Record<never,never>,bigint,bigint,'finish'>={
        pin:{definitionId:'native-model-'+protocol,version:'1',packageId:'context-fixtures',packageDigest:'a'.repeat(64),
          schemaVersion:1,codecId:quantity.id,codecVersion:1,codecManifestDigest:'0'.repeat(64)},
        input:quantity,state:quantity,output:quantity,manifest,memory:{},
        limits:{maxCalls:50,maxSteps:70,maxDepth:3},
        control:()=>({limits:{maxWork:2000000,maxActiveMs:10000,maxWallMs:15000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4,
          model:{maxCalls:1,maxRetries:0,maxOutputTokens:32}},
          knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:1,context:{scope:'model-catalog',revisions:new Map()}})},current:()=>true}),
        completion:{goal:'catalog quote',requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},
        initialize:v=>({next:'finish',state:v}),
        continuations:{finish:async(ctx)=>{
          const p=take(selectMemoryContext(ctx.root,ctx.memory,1,8192,{required:[ref],optional:[]}));
          const request:ModelRequest={system:'Return current budget',input:[{role:'user',text:'Quote two books'}],tools:[],
            output:{kind:'text'},maxOutputTokens:16,requestKey:'quote',action:'initial',reason:'quote'};
          const startCredentials=credentials;
          assert.equal((await model.generate(ctx.root,request)).status,'FAILED');
          assert.equal(credentials,startCredentials);
          const prepared=take(assembleMemoryModelRequest(ctx.root,ctx.memory,request,p));
          const turn=await generateMemoryModel(ctx.root,model,prepared);
          if(withdraw){
            assert.notEqual(turn.status,'COMPLETE');
            h.allowShared(true);
            return {kind:'complete',outcome:{status:'REJECT',reason:{code:'STALE',message:'Budget unavailable'}}};
          }
          assert.equal(turn.status,'COMPLETE');
          assert.equal(turn.value.text,'2400');
          const second=take(assembleMemoryModelRequest(ctx.root,ctx.memory,{...request,requestKey:'second'},p));
          assert.notEqual((await generateMemoryModel(ctx.root,model,second)).status,'COMPLETE');
          assert.equal(credentials,startCredentials+1);
          return {kind:'complete',outcome:{status:'COMPLETE',value:BigInt(turn.value.text)}};
        }},
      };
      const def={...d,pin:{...d.pin,codecManifestDigest:take(definitionManifestDigest(d,defaultDurableStoreLimits()))}};
      const workflow=take(h.store.bind(def));
      const n=observed.length;
      for(const stale of [false,true]){
        withdraw=stale;
        const run=take(await workflow.start(protocol+(stale?'-withdraw':'-quote'),2n));
        const end=take(await workflow.resume(run.id,run.revision));
        assert.equal(end.phase,stale?'REJECTED':'SUCCEEDED');
        const sql=new DatabaseSync(join(h.dir,'client.sqlite'));
        try{
          const rows=sql.prepare('SELECT admission_id,charge_json,model_dispatch_state FROM dh_reservation WHERE root_id=?').all(run.id);
          const attempts=rows.filter(r=>(JSON.parse(String(r.charge_json)) as {modelCalls?:number}).modelCalls===1);
          assert.equal(attempts.length,1);assert.match(String(attempts[0]?.admission_id),/^call:/);
          assert.ok(rows.every(r=>r.model_dispatch_state===null));
        }finally{sql.close();}
      }
      assert.equal(observed.length,n+1);
      assert.ok(JSON.stringify(observed[n]?.body).includes('2400'));
      assert.equal(credentials,2);
    }
  }finally{server.close();await once(server,'close');h.close();}
});

test('T05d: current workshop downtime memory changes the actual SciPy schedule in the durable root',
  {skip:process.env.DH_PYTHON===undefined?'DH_PYTHON not configured':false},async()=>{
  const domain:MemoryDomain<{availability:string}>={id:'workshop-availability',pin:'v1',
    fields:{availability:field(text,'workshop-machine')}};
  const manifest=DurableRebindManifest.declare(r=>r.memory(domain));
  const h=harness(manifest,{activeSliceMs:15000,localOperationMs:16000});
  try{
    const tasks:readonly Task[]=[
      {id:'a-inspect',order:'a',stage:'inspection',machine:'inspection',duration:2,after:[]},
      {id:'a-repair',order:'a',stage:'repair',machine:'repair',duration:3,after:['a-inspect']},
      {id:'a-qc',order:'a',stage:'qc',machine:'qc',duration:1,after:['a-repair']},
      {id:'b-inspect',order:'b',stage:'inspection',machine:'inspection',duration:1,after:[]},
      {id:'b-repair',order:'b',stage:'repair',machine:'repair',duration:2,after:['b-inspect']},
      {id:'b-qc',order:'b',stage:'qc',machine:'qc',duration:2,after:['b-repair']},
    ];
    const script=fileURLToPath(new URL('../../../../examples/qualification/workshop/solver.py',import.meta.url));
    const solver=new SolverElement(new CliElement(12000),process.env.DH_PYTHON!,[script]);
    const memory=take(h.store.memory(domain));
    const original=take(memory.capture('availability',scope,candidate('normal','workshop-machine')));
    let selected=original;
    const d:DurableWorkflowDefinition<bigint,Record<never,never>,bigint,bigint,'finish'>={
      pin:{definitionId:'workshop-memory-schedule',version:'1',packageId:'context-fixtures',packageDigest:'a'.repeat(64),
        schemaVersion:1,codecId:quantity.id,codecVersion:1,codecManifestDigest:'0'.repeat(64)},
      input:quantity,state:quantity,output:quantity,manifest,memory:{},
      limits:{maxCalls:12,maxSteps:18,maxDepth:3},
      control:()=>({limits:{maxWork:2000000,maxActiveMs:15000,maxWallMs:18000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
        knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:1,context:{scope:'workshop',revisions:new Map()}})},current:()=>true}),
      completion:{goal:'verified workshop schedule',requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},
      initialize:v=>({next:'finish',state:v}),
      continuations:{finish:async(ctx,state)=>{
        const projection=selectMemoryContext(ctx.root,ctx.memory,1,8192,{required:[selected],optional:[]});
        if(projection.kind!=='accepted')return {kind:'complete',outcome:{status:'REJECT',reason:{code:'AVAILABILITY_UNAVAILABLE',message:'Current machine availability required'}}};
        const availability=values(projection.value.text).get('availability');
        if(availability!=='normal'&&availability!=='downtime')throw Error('UNEXPECTED_AVAILABILITY');
        const p=availability==='normal'?baseline:downtime;
        const result=await ctx.root.invokeOutcome(async()=>{
          const facts=validateTasks(tasks,p);
          if(facts.status!=='COMPLETE')return facts;
          const solved=await solver.solve(facts.value,p);
          if(solved.status!=='COMPLETE')return solved;
          if(!validateSchedule(tasks,p,solved.value.starts,solved.value.makespan))
            return {status:'UNKNOWN',reason:{code:'STALE_OR_INVALID_SCHEDULE',message:'Schedule unavailable'}} as const;
          assert.equal(solved.value.solver,'1.17.0');
          return {status:'COMPLETE',value:BigInt(solved.value.makespan)} as const;
        });
        if(result.status==='COMPLETE'&&!currentMemoryContext(ctx.root,projection.value))return {kind:'complete',outcome:{status:'REJECT',reason:{code:'STALE_SCHEDULE',message:'Availability changed'}}};
        if(result.status==='COMPLETE')return {kind:'complete',outcome:result};
        if(result.status==='REJECT'||result.status==='FAILED')return {kind:'complete',outcome:{status:result.status,reason:result.reason}};
        return {kind:'unknown',next:'finish',state,reason:result.reason.code};
      }},
    };
    const definition={...d,pin:{...d.pin,codecManifestDigest:take(definitionManifestDigest(d,defaultDurableStoreLimits()))}};
    const workflow=take(h.store.bind(definition));
    const execute=async(key:string)=>{
      const start=take(await workflow.start(key,1n));
      const end=take(await workflow.resume(start.id,start.revision));
      return {end,outcome:take(workflow.readResult(start.id)).outcome};
    };
    // Baseline lower bound: two repairs total five units, earliest start >=1,
    // and final QC >=1; schedule B repair 1..3, A repair 3..6, A QC 6..7 achieves 7.
    const first=await execute('workshop-normal');
    assert.equal(first.end.phase,'SUCCEEDED');
    assert.deepEqual(first.outcome,{status:'COMPLETE',value:7n});
    selected=take(memory.correct('availability',original,candidate('downtime','workshop-machine','2')));
    // Three-unit A repair cannot fit before closure [3,6), so earliest finish 9 plus QC 1.
    const second=await execute('workshop-downtime');
    assert.equal(second.end.phase,'SUCCEEDED');
    assert.deepEqual(second.outcome,{status:'COMPLETE',value:10n});
    assert.equal(solver.calls,2);
    take(memory.revoke(selected));
    const third=await execute('workshop-revoked');
    assert.equal(third.end.phase,'REJECTED');
    assert.equal(solver.calls,2);
  }finally{h.close();}
});
