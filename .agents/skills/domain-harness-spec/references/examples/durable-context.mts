import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {ClientWorkflowStoreElement,DurableRebindManifest,selectMemoryContext} from '@kaicreator/domain-harness';
import type {DurableReply,DurableValueCodec,DurableWorkflowDefinition,KnownStoreIdentity,MemoryDomain,MemoryRef,MemoryScope,StoreOptions} from '@kaicreator/domain-harness';

const ok=<T,>(value:T):DurableReply<T>=>({kind:'accepted',value});
const deny=<T,>():DurableReply<T>=>({kind:'rejected',code:'SCOPE_DENIED'});
const take=<T,>(r:DurableReply<T>):T=>{if(r.kind!=='accepted')throw Error(r.code);return r.value;};
const integer:DurableValueCodec<number>={id:'cents',version:1,encode:v=>v,
  decode:v=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0?ok(v):deny()};
const scope:MemoryScope={kind:'user',id:'buyer'};
const domain:MemoryDomain<{budget:number}>={id:'catalog',pin:'v1',fields:{budget:{
  codec:integer,scopes:['user'],maxEntries:8,retentionMs:60000,
  confirm:c=>c.origin==='user'&&c.provenance[0]?.sourceId==='budget'
    ?ok({value:c.value,confirmation:{status:'confirmed',source:c.provenance[0]}}):deny()
}}};
const manifest=DurableRebindManifest.declare(r=>r.memory(domain));
let selected:MemoryRef;
const definition:DurableWorkflowDefinition<number,Record<never,never>,number,number,'quote'|'deliver'>={
  pin:{definitionId:'budget-quote',version:'1',packageId:'example',packageDigest:'a'.repeat(64),
    schemaVersion:1,codecId:integer.id,codecVersion:1,codecManifestDigest:'0'.repeat(64)},
  input:integer,state:integer,output:integer,memory:{},manifest,
  limits:{maxCalls:20,maxSteps:30,maxDepth:2},
  control:()=>({limits:{maxWork:2000000,maxActiveMs:10000,maxWallMs:20000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
    knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:1,context:{scope:'catalog',revisions:new Map()}})},current:()=>true}),
  completion:{goal:'quote two books',requiredKnowledge:[],terminalReads:0,validate:value=>value===2400?{status:'COMPLETE',value:undefined}:{status:'REJECT',reason:{code:'PRICE',message:'Unexpected price'}}},
  initialize:quantity=>({next:'quote',state:quantity}),
  continuations:{
    quote:async(ctx,quantity)=>{
      const projection=selectMemoryContext(ctx.root,ctx.memory,1,8192,{required:[selected],optional:[]});
      if(projection.kind!=='accepted')return {kind:'complete',outcome:{status:'REJECT',reason:{code:'BUDGET',message:'Budget unavailable'}}};
      const rows=JSON.parse(projection.value.text) as readonly {value:number}[];
      const budget=rows[0]?.value;
      const quote=await ctx.root.invoke(()=>1200*quantity);
      if(quote.status!=='COMPLETE')return {kind:'unknown',next:'quote',state:quantity,reason:quote.reason.code};
      if(budget===undefined||quote.value>budget)return {kind:'complete',outcome:{status:'REJECT',reason:{code:'BUDGET',message:'Over budget'}}};
      return {kind:'checkpoint',next:'deliver',state:quote.value};
    },
    deliver:async(ctx,total)=>{
      // Re-read current authority before delivering a resumed quote.
      const projection=selectMemoryContext(ctx.root,ctx.memory,1,8192,{required:[selected],optional:[]});
      if(projection.kind!=='accepted')return {kind:'complete',outcome:{status:'REJECT',reason:{code:'BUDGET',message:'Budget unavailable'}}};
      const rows=JSON.parse(projection.value.text) as readonly {value:number}[];
      return rows[0]&&total<=rows[0].value
        ?{kind:'complete',outcome:{status:'COMPLETE',value:total}}
        :{kind:'complete',outcome:{status:'REJECT',reason:{code:'BUDGET',message:'Over budget'}}};
    }
  }
};
// In a generated Domain App this digest is normally emitted at generation time.
const pinned={...definition,pin:{...definition.pin,codecManifestDigest:take(DurableRebindManifest.definitionDigest(definition))}};
const dir=mkdtempSync(join(tmpdir(),'dh-installed-context-')),identityFile=join(dir,'host-known.json');
let known:KnownStoreIdentity|undefined,canRead=true;
const options:StoreOptions={path:join(dir,'client.sqlite'),namespace:'example',storeId:'catalog',declarations:manifest,
  limits:{activeSliceMs:5000,localOperationMs:6000},policy:{
    currentOwner:()=>({id:'host',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
    authorize:r=>r.action==='read'&&!canRead?deny():ok(undefined),
    trustedNow:()=>ok({wallMs:1000,sourceId:'host-clock'}),
    confirmContinuity:identity=>JSON.stringify(identity)===JSON.stringify(known)?ok(undefined):deny(),
    verifyCurrentness:async()=>deny(),confirmExclusiveMaintenance:()=>ok(undefined),confirmFormerStopped:()=>deny()
  }};
let store:ClientWorkflowStoreElement|undefined;
const fact=(value:number,revision:string)=>({value,origin:'user' as const,sources:[],provenance:[{sourceId:'budget',revision,scope}]});
try{
  store=take(ClientWorkflowStoreElement.open(options,'create-new'));
  known=take(store.inspectIdentity());
  writeFileSync(identityFile,JSON.stringify(known));
  canRead=false;assert.equal(store.inspectIdentity().kind,'rejected');canRead=true;
  const memory=take(store.memory(domain));
  selected=take(memory.capture('budget',scope,fact(2400,'1')));
  let workflow=take(store.bind(pinned));
  const run=take(await workflow.start('quote',2));
  const suspended=take(await workflow.resume(run.id,run.revision));
  assert.equal(suspended.phase,'RUNNING');
  take(store.close());assert.equal(store.inspectIdentity().kind,'rejected');
  known=JSON.parse(readFileSync(identityFile,'utf8')) as KnownStoreIdentity;
  store=take(ClientWorkflowStoreElement.open(options,'open-known'));
  assert.deepEqual(take(store.inspectIdentity()),known);
  workflow=take(store.bind(pinned));
  const done=take(await workflow.resume(run.id,suspended.revision));
  assert.equal(done.phase,'SUCCEEDED');
  assert.deepEqual(take(workflow.readResult(run.id)).outcome,{status:'COMPLETE',value:2400});
  const current=take(store.memory(domain));
  selected=take(current.correct('budget',selected,fact(2300,'2')));
  const revised=take(await workflow.start('revised-quote',2));
  const rejected=take(await workflow.resume(revised.id,revised.revision));
  assert.equal(rejected.phase,'REJECTED');
  console.log('INSTALLED_DURABLE_CONTEXT_PASS');
}finally{store?.close();rmSync(dir,{recursive:true,force:true});}
