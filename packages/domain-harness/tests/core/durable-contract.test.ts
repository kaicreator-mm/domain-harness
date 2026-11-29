import assert from 'node:assert/strict';
import test from 'node:test';
import { canonicalPolicy, decodePolicy, defaultDurableStoreLimits, policyDigest, resolveDurableLimits, snapshotDefinitionPin, definitionPinDigest } from '../../src/durable-contract.js';
import type { DurableValueCodec, DurableReply, DurableDeclarationRegistry, WaitSource, DurableWorkflowDefinition } from '../../src/durable-contract.js';
import { canonicalDurableJson, decodeDurableValue, encodeDurableValue, DurableRebindManifest, inspectRebindManifest, definitionManifestDigest, bindDurableDefinition } from '../../src/durable-codec.js';

function value<T>(reply: DurableReply<T>): T {
  assert.equal(reply.kind, 'accepted');
  if (reply.kind !== 'accepted') throw Error('expected accepted');
  return reply.value;
}

test('T01a: default policy immutable, complete, canonical and configurable', () => {
  const p = defaultDurableStoreLimits();
  assert.equal(Object.keys(p).length, 29);
  assert.equal(p.maxRecordBytes, 65536);
  assert.ok(Object.isFrozen(p));
  assert.notEqual(defaultDurableStoreLimits(), p);
  const high = value(resolveDurableLimits({maxRecordBytes:131072,maxRuns:2000,busyTimeoutMs:500}));
  const low = value(resolveDurableLimits({maxRecordBytes:32768}));
  assert.equal(high.maxRecordBytes, 131072);
  assert.equal(low.maxRecordBytes, 32768);
  assert.notEqual(policyDigest(high), policyDigest(p));
  assert.deepEqual(value(decodePolicy(canonicalPolicy(high), policyDigest(high))), high);
  assert.equal(decodePolicy('{}',policyDigest(p)).kind,'rejected');
  assert.equal(decodePolicy(canonicalPolicy(high),policyDigest(p)).kind,'rejected');
});
test('T01a: reject invalid overrides and prevent task-level escalation', () => {
  const p = defaultDurableStoreLimits();
  for (const bad of [{maxRuns:Infinity},{maxRuns:NaN},{maxRuns:-1},{maxRuns:0},{maxRuns:Number.MAX_SAFE_INTEGER+1},
    {maxReturnItems:1001},{maxSafeRetries:-1},{maxRecordBytes:undefined},{unexpected:1},{maxManagedFiles:1}]) {
    assert.equal(resolveDurableLimits(bad as never).kind,'rejected');
  }
  let called = false;
  const accessor = {get maxRuns(){called=true;return 500;}};
  assert.equal(resolveDurableLimits(accessor).kind,'rejected');
  assert.equal(called,false);
  assert.equal(resolveDurableLimits(new Proxy({},{})).kind,'rejected');
  assert.equal(resolveDurableLimits(Object.create({maxRuns:500})).kind,'rejected');
  assert.equal(resolveDurableLimits({maxRuns:1},p,'run').kind,'rejected');
  assert.equal(resolveDurableLimits({maxRecordBytes:65537},p,'workflow').kind,'rejected');
  assert.equal(value(resolveDurableLimits({maxRecordBytes:32768},p,'run')).maxRecordBytes,32768);
  assert.equal(value(resolveDurableLimits({maxReturnItems:10},p,'run')).maxReturnItems,10);
});
test('T01a: canonical bounded codec and invalid data do not invoke getters', () => {
  const p=defaultDurableStoreLimits();
  assert.equal(value(canonicalDurableJson({z:[2,1],a:'缅甸'},p,1000)),'{"a":"缅甸","z":[2,1]}');
  assert.equal(canonicalDurableJson('缅甸',p,7).kind,'rejected');
  const loop: Record<string,unknown>={};loop.loop=loop;
  const sparse = new Array<unknown>(3); sparse[2] = 1;
  for (const bad of [loop,1n,new Date(),Infinity,-0,undefined,new Array(100000000),sparse,new Proxy({},{}),
    JSON.parse('{"__proto__":1}'),{[Symbol()]:1}]) assert.equal(canonicalDurableJson(bad,p,1000).kind,'rejected');
  let touched=false;
  assert.equal(canonicalDurableJson({get x(){touched=true;return 1;}},p,1000).kind,'rejected');
  assert.equal(touched,false);
  assert.equal(canonicalDurableJson([[[1]]],{...p,maxDepth:2},1000).kind,'rejected');
});
test('T01a: real typed bigint and Date codec canonical round trips',()=>{
  const p=defaultDurableStoreLimits();
  const bigint:DurableValueCodec<bigint>={id:'quantity',version:1,encode:v=>v.toString(),decode:v=>
    typeof v==='string' && /^-?\d+$/.test(v)?{kind:'accepted',value:BigInt(v)}:{kind:'rejected',code:'CODEC_INVALID'}};
  const date:DurableValueCodec<Date>={id:'deadline',version:1,encode:v=>v.toISOString(),decode:v=>
    typeof v==='string' && Number.isFinite(Date.parse(v))?{kind:'accepted',value:new Date(v)}:{kind:'rejected',code:'CODEC_INVALID'}};
  assert.equal(value(decodeDurableValue(bigint,value(encodeDurableValue(bigint,1234567890123456789n,p,1000)),p,1000)),1234567890123456789n);
  assert.equal(decodeDurableValue(bigint,'"01"',p,1000).kind,'rejected');
  const t=new Date('2027-01-01T00:00:00.000Z');
  assert.equal(value(decodeDurableValue(date,value(encodeDurableValue(date,t,p,1000)),p,1000)).getTime(),t.getTime());
  assert.equal(decodeDurableValue(date,'"2027-01-01"',p,1000).kind,'rejected');
});

test('T01a: exact definition pin is immutable, canonical and distinct across versions', () => {
  const pin = {definitionId:'catalog-order',version:'1',packageId:'catalog',
    packageDigest:'a'.repeat(64),schemaVersion:1,codecId:'catalog-state',codecVersion:1,
    codecManifestDigest:'b'.repeat(64)};
  const frozen=value(snapshotDefinitionPin(pin,256));
  const digest=value(definitionPinDigest(pin,256));
  assert.ok(Object.isFrozen(frozen));
  const reverse=Object.fromEntries(Object.entries(pin).reverse()) as unknown as typeof pin;
  assert.equal(value(definitionPinDigest(reverse,256)),digest);
  assert.notEqual(value(definitionPinDigest({...pin,version:'2'},256)),digest);
  assert.notEqual(value(definitionPinDigest({...pin,packageId:'repair'},256)),digest);
  assert.equal(definitionPinDigest({...pin,packageDigest:'wrong'},256).kind,'rejected');
  assert.equal(snapshotDefinitionPin({...pin,codecVersion:0},256).kind,'rejected');
  assert.equal(snapshotDefinitionPin({...pin,definitionId:'a'.repeat(257)},256).kind,'rejected');
  let accessed=false;
  assert.equal(snapshotDefinitionPin({...pin,get version(){accessed=true;return '1';}},256).kind,'rejected');
  assert.equal(accessed,false);
  pin.version='3';
  assert.equal(frozen.version,'1');
});

import { createWorkflowSlot } from '../../src/workflow-slots.js';
const stringCodec: DurableValueCodec<string> = {
  id:'string-v1',version:1,encode:v=>v,decode:v=>typeof v==='string'?{kind:'accepted',value:v}:{kind:'rejected',code:'CODEC_INVALID'},
};
function source(id:string):WaitSource<string> {
  return {id,pin:'source-v1',codec:stringCodec,verify:async()=>({kind:'rejected',code:'SCOPE_DENIED'})};
}
test('T01a: registration order does not change digest, late registrar and conflict are refused',()=>{
  const p=defaultDurableStoreLimits();
  const a=source('approval'),b=source('external-job');
  let late:DurableDeclarationRegistry|undefined;
  const first=DurableRebindManifest.declare(r=>{late=r;r.wait(a);r.wait(b);});
  const second=DurableRebindManifest.declare(r=>{r.wait(b);r.wait(a);});
  assert.equal(value(inspectRebindManifest(first,p)),value(inspectRebindManifest(second,p)));
  assert.throws(()=>late?.wait(source('late')));
  assert.throws(()=>DurableRebindManifest.declare(r=>{r.wait(a);r.wait({...a,pin:'wrong'});}));
  assert.throws(()=>DurableRebindManifest.declare(r=>{r.wait(a);try{r.wait(a);}catch{ /* expected */ }}));
  assert.equal(inspectRebindManifest(Object.create(DurableRebindManifest.prototype),p).kind,'rejected');
});
test('T01a: actual native slot identity and mutation binding',()=>{
  const p=defaultDurableStoreLimits();
  const slot=createWorkflowSlot('catalog-key',(v):v is string=>typeof v==='string');
  const declaration={key:'catalog-quantity',slot,codec:stringCodec};
  const m=DurableRebindManifest.declare(r=>r.slot(declaration));
  assert.equal(inspectRebindManifest(m,p).kind,'accepted');
  assert.throws(()=>DurableRebindManifest.declare(r=>r.slot({...declaration,slot:{...slot}})));
  declaration.key='replacement';
  assert.equal(inspectRebindManifest(m,p).kind,'rejected');
});

function definition(id:string, manifest:DurableRebindManifest):DurableWorkflowDefinition<string,Record<never,never>,string,string,'finish'> {
  const def:DurableWorkflowDefinition<string,Record<never,never>,string,string,'finish'> = {
    pin:{definitionId:id,version:'1',packageId:'public-fixture',packageDigest:'a'.repeat(64),
      schemaVersion:1,codecId:stringCodec.id,codecVersion:1,codecManifestDigest:'0'.repeat(64)},
    input:stringCodec,state:stringCodec,output:stringCodec,memory:{},manifest,
    limits:{maxCalls:10,maxSteps:10,maxDepth:4},control:()=>({
      limits:{maxWork:100,maxActiveMs:1000,maxSettlementMs:100,maxNoProgress:10,maxEvents:100,maxActiveScopes:4},
      knowledge:{current:()=>({epoch:0,context:{scope:'fixture',revisions:new Map()}}),equal:(_k,a,b)=>a===b,maxItems:10},
      current:()=>true,
    }),
    completion:{goal:id,requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},
    initialize:v=>({next:'finish',state:v}),
    continuations:{finish:async(_ctx,v)=>({kind:'complete',outcome:{status:'COMPLETE',value:v}})},
  };
  return {...def,pin:{...def.pin,codecManifestDigest:value(definitionManifestDigest(def,defaultDurableStoreLimits()))}};
}
test('T01a: exact definition reachable native registry, pin and mutable declaration rejection',()=>{
  const p=defaultDurableStoreLimits();
  const wait=source('approval');
  const local=DurableRebindManifest.declare(r=>r.wait(wait));
  const registry=DurableRebindManifest.declare(r=>{r.wait(wait);r.wait(source('other'));});
  const def=definition('catalog',local);
  const b=value(bindDurableDefinition(def,registry,p));
  assert.equal(b.current(),true);
  assert.equal(b.pin.definitionId,'catalog');
  assert.equal(bindDurableDefinition({...def,pin:{...def.pin,codecManifestDigest:'f'.repeat(64)}},registry,p).kind,'rejected');
  const substitute=DurableRebindManifest.declare(r=>r.wait({...wait}));
  assert.equal(bindDurableDefinition(def,substitute,p).kind,'rejected');
  assert.equal(bindDurableDefinition(def,DurableRebindManifest.declare(()=>{}),p).kind,'rejected');
  assert.equal(bindDurableDefinition({...def,limits:{...def.limits,maxSteps:11}},registry,p).kind,'rejected');
  assert.equal(bindDurableDefinition({...def,durableLimits:{maxRuns:10}},registry,p).kind,'rejected');
  Object.assign(wait,{pin:'modified'});
  assert.equal(b.current(),false);
});
test('T01a: recursively registered child exact pin and nested declaration change',()=>{
  const p=defaultDurableStoreLimits();
  const wait=source('maintenance-wait');
  const child=definition('maintenance',DurableRebindManifest.declare(r=>r.wait(wait)));
  const childSlot={key:'maintenance-step',pin:child.pin,input:child.input,output:child.output};
  const def=definition('parent',DurableRebindManifest.declare(r=>r.child(childSlot,child)));
  const incomplete=DurableRebindManifest.declare(r=>r.child(childSlot,child));
  assert.equal(bindDurableDefinition(def,incomplete,p).kind,'rejected');
  const all=DurableRebindManifest.declare(r=>{r.child(childSlot,child);r.wait(wait);});
  const b=value(bindDurableDefinition(def,all,p));
  assert.equal(b.current(),true);
  Object.assign(child.continuations,{finish:async()=>({kind:'unknown'})});
  assert.equal(b.current(),false);
});
