// Actual child process owns the persisted Run until the parent observes its exit.
import { setInterval, clearInterval } from 'node:timers';
import { DurableClientStore } from '../../dist/durable-store.js';
import { executeDeclaredActorStage } from '../../dist/native-workflow-composition.js';
import { DurableRebindManifest, definitionManifestDigest } from '../../dist/durable-codec.js';
import { defaultDurableStoreLimits } from '../../dist/durable-contract.js';
const [path,runId,encodedIdentity,nonce,checkpoint]=process.argv.slice(2);
const known=JSON.parse(encodedIdentity);
const ok=value=>({kind:'accepted',value});
const deny=code=>({kind:'rejected',code});
const take=r=>{if(r.kind!=='accepted')throw Error(r.code);return r.value;};
let manifest=DurableRebindManifest.declare(()=>{});
const codec={id:'quantity',version:1,encode:v=>v.toString(),decode:v=>typeof v==='string'&&/^[1-9]\d*$/.test(v)?ok(BigInt(v)):deny('CODEC_INVALID')};
const owner={id:'child-owner',hostId:'local',processId:process.pid,incarnationNonce:nonce};
const policy={
  authorize:()=>ok(undefined),currentOwner:()=>owner,
  confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?ok(undefined):deny('RESTORE_UNPROVEN'),
  trustedNow:()=>ok({wallMs:Date.now(),sourceId:'clock'}),
  confirmFormerStopped:()=>deny('OWNER_UNPROVEN'),confirmExclusiveMaintenance:()=>deny('OWNER_UNPROVEN'),
  verifyCurrentness:async()=>deny('RESTORE_UNPROVEN'),
};
const id='owner-catalog';
const definition={
  pin:{definitionId:id,version:'1',packageId:'run-fixtures',packageDigest:'a'.repeat(64),schemaVersion:1,codecId:codec.id,codecVersion:1,codecManifestDigest:'0'.repeat(64)},
  input:codec,state:codec,output:codec,memory:{},manifest,
  limits:{maxCalls:10,maxSteps:15,maxDepth:4},
  control:()=>({limits:{maxWork:1000000,maxActiveMs:1000,maxWallMs:5000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
    knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:0,context:{scope:id,revisions:new Map()}})},current:()=>true}),
  completion:{goal:id,requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},
  initialize:v=>({next:'finish',state:v}),
  continuations:{finish:async(_ctx,v)=>({kind:'complete',outcome:{status:'COMPLETE',value:v}})},
};
if(checkpoint==='native-safe'||checkpoint==='native-unsealed'){
  definition.continuations.finish=async(_ctx,v)=>{
    if(v===12n){
      if(checkpoint==='native-unsealed'){
        process.send({owner,claimed:take(store.inspect(runId))});
        await new Promise(()=>{setInterval(()=>{},1000);});
        throw Error('unreachable');
      }
      return {kind:'checkpoint',next:'finish',state:84n};
    }
    return {kind:'complete',outcome:{status:'COMPLETE',value:v*2n}};
  };
}
let actor;
if(checkpoint==='native-actor'){
  const leaf={...definition,pin:{...definition.pin,definitionId:'owner-actor-stage'},completion:{...definition.completion,goal:'owner-actor-stage'}};
  leaf.pin.codecManifestDigest=take(definitionManifestDigest(leaf,defaultDurableStoreLimits()));
  actor={key:'actor',pin:leaf.pin,input:codec,output:codec,stages:['prepare'],
    validateStage:(stage,input)=>stage==='prepare'&&input===12n?ok(undefined):deny('INVALID_DEFINITION'),
    runStage:async()=>{
      process.send({owner,claimed:take(store.inspect(runId))});
      await new Promise(()=>{setInterval(()=>{},1000);});
      throw Error('unreachable');
    }};
  manifest=DurableRebindManifest.declare(r=>r.actor(actor));
  definition.manifest=manifest;
}
definition.pin.codecManifestDigest=take(definitionManifestDigest(definition,defaultDurableStoreLimits()));
const store=take(DurableClientStore.open({path,namespace:'app',storeId:'owner',declarations:manifest,policy},'open-known'));
const bound=take(store.bind(definition));
const claimed=take(store.claimRun(bound,runId,0));
if(checkpoint==='native-safe'||checkpoint==='native-unsealed'){
  const result=take(await store.executeInitialContinuation(bound,runId,claimed));
  if(checkpoint!=='native-safe') throw Error('native-unsealed unexpectedly returned');
  process.send({owner,claimed:result});
  const hold=setInterval(()=>{},1000);
  process.on('disconnect',()=>{clearInterval(hold);store.close();});
  await new Promise(()=>{});
}
const boundary=checkpoint==='checkpoint'?take(store.rootCheckpoint(bound,runId,claimed,{next:'finish',state:84n})):checkpoint==='reservation'?take(store.reserveRootEntry(bound,runId,claimed)):undefined;
if(checkpoint==='native-actor'){
  const pending=take(store.rootCheckpoint(bound,runId,claimed,{next:'finish',state:12n,
    pending:{parentId:runId,kind:'actor',declaration:actor,instanceKey:'kill-stage',input:12n,stage:'prepare'}}));
  const session=take(store.bindInitialNativeSession(bound,runId,pending.run));
  await session.run(async root=>{
    await executeDeclaredActorStage(root,pending.pending[0].id);
    throw Error('unreachable');
  },definition.completion);
  throw Error('native-actor did not reach kill barrier');
}
if(checkpoint==='native-node'){
  const session=take(store.bindInitialNativeSession(bound,runId,claimed));
  await session.run(async root=>{
    await root.node({id:'pure-node-kill',goal:'kill boundary',requiredKnowledge:[],replay:'pure-read-only',
      before:()=>({status:'COMPLETE',value:undefined}),run:async()=>{
        process.send({owner,claimed:take(store.inspect(runId))});
        await new Promise(()=>{setInterval(()=>{},1000);});
        throw Error('unreachable');
      },after:()=>({status:'COMPLETE',value:undefined}),project:()=>({effect:'none',detail:null})},
      12n,{knowledge:{maxItems:1,equal:Object.is,current:()=>({epoch:0,context:{scope:id,revisions:new Map()}})},current:()=>true});
    throw Error('unreachable');
  },definition.completion);
  throw Error('native-node did not reach kill barrier');
}
if(checkpoint==='native-call'){
  const session=take(store.bindInitialNativeSession(bound,runId,claimed));
  await session.run(async root=>{
    await root.work(7,async ()=>{
      process.send({owner,claimed:take(store.inspect(runId))});
      await new Promise(()=>{setInterval(()=>{},1000);});
      throw Error('unreachable');
    });
    throw Error('unreachable');
  },definition.completion);
  throw Error('native-call did not reach kill barrier');
}
process.send({owner,claimed:boundary?.run??claimed});
const timer=setInterval(()=>{},1000);
process.on('disconnect',()=>{clearInterval(timer);store.close();});
