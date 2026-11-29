import assert from 'node:assert/strict';
import test from 'node:test';
import { canonicalPolicy, decodePolicy, defaultDurableStoreLimits, policyDigest, resolveDurableLimits, intersectDurableLimits, snapshotDefinitionPin, definitionPinDigest } from '../../src/durable-contract.js';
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
      limits:{maxWork:1000000,maxActiveMs:1000,maxSettlementMs:100,maxNoProgress:10,maxEvents:100,maxActiveScopes:4},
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

import { bindWorkflowFunction } from '../../src/workflow-capabilities.js';
import type { WorkflowRegionDefinition } from '../../src/workflow-region-contract.js';
import type { StandardWorkflowOutcome } from '../../src/standard-workflow.js';
import type { MemoryDomain, OperationAdapter, PersistentActor, PersistentRegion } from '../../src/durable-contract.js';

test('T01a: actual registry actor, memory, operation and native region declarations bind and refuse replacements',()=>{
  const p=defaultDurableStoreLimits();
  const pin=definition('nested',DurableRebindManifest.declare(()=>{})).pin;
  const ok=<T>(v:T):StandardWorkflowOutcome<T>=>({status:'COMPLETE',value:v});
  const stages=['prepare','finish'];
  const actor:PersistentActor<string,string>={key:'actor',pin,input:stringCodec,output:stringCodec,stages,
    validateStage:()=>({kind:'accepted',value:undefined}),runStage:async(_s,v)=>ok(v)};
  const scopes:['workflow','user']=['workflow','user'];
  const memory:MemoryDomain<{preference:string}>={id:'preferences',pin:'v1',fields:{preference:{
    codec:stringCodec,scopes,maxEntries:2,retentionMs:1000,confirm:()=>({kind:'rejected',code:'SCOPE_DENIED'})}}};
  const operation:OperationAdapter<string,string,string>={providerId:'provider',adapterId:'catalog',adapterPin:'v1',
    resourceNamespace:()=> 'catalog',input:stringCodec,descriptor:stringCodec,output:stringCodec,
    makeReadback:(_ref,input)=>input,resourceKey:v=>v,replay:'never',
    dispatch:async(_ref,input)=>ok(input),readback:async original=>ok(original.descriptor),
    classify:original=>({kind:'accepted',value:{kind:'unknown',operationId:original.original.operationId,code:'PROVIDER_UNKNOWN'}})};
  const slot=createWorkflowSlot('value',(v):v is string=>typeof v==='string');
  const capability=bindWorkflowFunction<string,string>({id:'lookup',description:'lookup',inputs:{value:slot},outputs:{value:slot},
    input:r=>r.read('value',slot),node:{id:'lookup',goal:'lookup',requiredKnowledge:[],replay:'pure-read-only',
      before:()=>ok(undefined),run:v=>ok(v),after:()=>ok(undefined),project:()=>({effect:'none',detail:null})},
    output:(v,w)=>w.put('value',slot,v)});
  const regionDef:WorkflowRegionDefinition<string,string>={id:'region',goal:'query',constraints:[],
    limits:{maxWork:100,maxDescendantDepth:1,maxCandidateBytes:1024,maxJsonDepth:8,maxJsonItems:100,maxNodes:2,maxBindings:2,maxEdits:1,maxProjectionBytes:1024},
    capabilities:[capability],knowledge:{maxItems:1,equal:Object.is,current:()=>({epoch:0,context:{scope:'region',revisions:new Map()}})},
    current:()=>true,requiredKnowledge:[],optionalKnowledge:[],contextSlots:{value:slot},layout:[],replay:'pure-read-only',
    refresh:()=>ok({changed:[],dependencies:[],observations:[],slotEvidence:{}}),
    plan:v=>ok({source:'native',proposal:{runId:v.runId,regionId:v.regionId,planRevision:v.planRevision??0,factRevision:v.factRevision,action:'finish',edits:[]}}),
    admit:()=>ok(undefined),canSkip:()=>ok(undefined),canRebind:()=>ok(undefined),complete:()=>ok('done')};
  const region:PersistentRegion<string,string>={key:'region',pin,input:stringCodec,output:stringCodec,definition:regionDef};
  const add=(r:DurableDeclarationRegistry)=>{r.actor(actor);r.memory(memory);r.operation(operation);r.region(region);};
  const local=DurableRebindManifest.declare(add),registry=DurableRebindManifest.declare(add);
  const root=definition('registry-root',local);
  const bound=value(bindDurableDefinition(root,registry,p));
  assert.ok(bound.current());
  assert.equal(bindDurableDefinition(root,DurableRebindManifest.declare(r=>{r.actor(actor);r.memory(memory);r.operation(operation);}),p).kind,'rejected');
  assert.throws(()=>DurableRebindManifest.declare(r=>r.actor({...actor,stages:['finish','finish']})));
  assert.throws(()=>DurableRebindManifest.declare(r=>r.memory({...memory,fields:{preference:{...memory.fields.preference,scopes:['user','user']}}})));
  assert.throws(()=>DurableRebindManifest.declare(r=>r.operation({...operation,replay:'always' as never})));
  assert.throws(()=>DurableRebindManifest.declare(r=>r.region({...region,definition:{...regionDef,capabilities:[{...capability}]}})));
  const changed=DurableRebindManifest.declare(r=>r.region({...region,definition:{...regionDef,replay:'never'}}));
  const original=DurableRebindManifest.declare(r=>r.region(region));
  assert.notEqual(value(inspectRebindManifest(changed,p)),value(inspectRebindManifest(original,p)));
  stages.push('extra');
  assert.equal(bound.current(),false);
  stages.pop();assert.equal(bound.current(),true);
  scopes.reverse();assert.equal(bound.current(),false);
});

test('T01c: narrowed durable profile survives canonical decoding and intersection cannot grant larger allowance',()=>{
  const p=defaultDurableStoreLimits();
  const original=value(resolveDurableLimits({maxReturnItems:10,maxRecordBytes:32768},p,'run'));
  assert.equal(decodePolicy(canonicalPolicy(original),policyDigest(original)).kind,'rejected');
  assert.deepEqual(value(decodePolicy(canonicalPolicy(original),policyDigest(original),'run')),original);
  const changed=value(resolveDurableLimits({maxRecordBytes:131072,maxReturnItems:5,maxReconcileSubjectsPerCall:5}));
  const effective=value(intersectDurableLimits(original,changed));
  assert.equal(effective.maxRecordBytes,32768);
  assert.equal(effective.maxReturnItems,5);
  assert.ok(Object.isFrozen(effective));
  assert.ok(Object.entries(effective).every(([key,n])=>n<=original[key as keyof typeof original]&&n<=changed[key as keyof typeof changed]));
  const malformed={...original,maxRuns:'1000'} as unknown as typeof original;
  assert.equal(decodePolicy(canonicalPolicy(malformed),policyDigest(malformed),'run').kind,'rejected');
});
