import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { ClientWorkflowStoreElement } from '../../src/durable-workflow.js';
import { DurableRebindManifest } from '../../src/durable-codec.js';
import { defaultDurableStoreLimits } from '../../src/durable-contract.js';
import type { DurableReply, DurableValueCodec, MemoryDomain, MemoryField, MemoryRef, MemoryScope, TrustedHostPolicy } from '../../src/durable-contract.js';
import { projectMemoryFacts } from '../../src/workflow-memory-context.js';
import { SQLiteDatabaseElement } from '@kaicreator/domain-harness';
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
function harness(declarations:DurableRebindManifest) {
  const dir=mkdtempSync(join(tmpdir(),'dh-context-recall-'));
  let allow=true;
  const policy:TrustedHostPolicy={
    authorize:r=>r.action==='memory-read'&&!allow?denied():accepted(undefined),
    currentOwner:()=>({id:'context-test',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
    confirmContinuity:()=>denied(),trustedNow:()=>accepted({wallMs:1000,sourceId:'clock'}),
    verifyCurrentness:async()=>denied(),confirmExclusiveMaintenance:()=>accepted(undefined),confirmFormerStopped:()=>denied(),
  };
  const store=take(ClientWorkflowStoreElement.open({path:join(dir,'client.sqlite'),namespace:'context',storeId:'client',declarations,policy},'create-new'));
  return {dir,store,allowRead:(v:boolean)=>{allow=v;},close:()=>{store.close();rmSync(dir,{recursive:true,force:true});}};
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
