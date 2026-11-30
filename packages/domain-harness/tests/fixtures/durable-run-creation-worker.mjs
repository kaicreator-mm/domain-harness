// Actual independent OS process and SQLite connection. Barrier applies before either process inserts.
import { existsSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { DurableClientStore } from '../../dist/durable-store.js';
import { DurableRebindManifest, definitionManifestDigest } from '../../dist/durable-codec.js';
import { defaultDurableStoreLimits } from '../../dist/durable-contract.js';
const [path,dir,side,encodedIdentity]=process.argv.slice(2);
const known=JSON.parse(encodedIdentity);
const ok=value=>({kind:'accepted',value});
const deny=code=>({kind:'rejected',code});
const take=r=>{if(r.kind!=='accepted')throw Error(r.code);return r.value;};
const manifest=DurableRebindManifest.declare(()=>{});
const codec={id:'race-quantity',version:1,encode:v=>v.toString(),decode:v=>typeof v==='string'&&/^[1-9]\d*$/.test(v)?ok(BigInt(v)):deny('CODEC_INVALID')};
const policy={
  authorize:()=>ok(undefined),
  currentOwner:()=>({id:'worker-'+side,hostId:'fixture-local',processId:process.pid,incarnationNonce:side}),
  confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?ok(undefined):deny('RESTORE_UNPROVEN'),
  trustedNow:()=>ok({wallMs:Date.now(),sourceId:'test-wall'}),
  confirmFormerStopped:()=>deny('OWNER_UNPROVEN'),confirmExclusiveMaintenance:()=>deny('OWNER_UNPROVEN'),
  verifyCurrentness:async()=>deny('RESTORE_UNPROVEN'),
};
const definition={
  pin:{definitionId:'race-catalog',version:'1',packageId:'race-fixture',packageDigest:'a'.repeat(64),schemaVersion:1,codecId:codec.id,codecVersion:1,codecManifestDigest:'0'.repeat(64)},
  input:codec,state:codec,output:codec,memory:{},manifest,
  limits:{maxCalls:10,maxSteps:15,maxDepth:4},
  control:()=>({limits:{maxWork:1000000,maxActiveMs:1000,maxWallMs:15000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
    knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:0,context:{scope:'app',revisions:new Map()}})},current:()=>true}),
  completion:{goal:'race-catalog',requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},
  initialize:v=>{
    writeFileSync(join(dir,'ready-'+side),String(process.pid),{flag:'wx'});
    const until=Date.now()+10000;
    const wait=new Int32Array(new SharedArrayBuffer(4));
    while(!existsSync(join(dir,'ready-'+(side==='a'?'b':'a')))){
      if(Date.now()>until)throw Error('barrier timeout');
      Atomics.wait(wait,0,0,10);
    }
    return {next:'finish',state:v*2n};
  },
  continuations:{finish:async(_ctx,v)=>({kind:'complete',outcome:{status:'COMPLETE',value:v}})},
};
definition.pin.codecManifestDigest=take(definitionManifestDigest(definition,defaultDurableStoreLimits()));
const store=take(DurableClientStore.open({path,namespace:'app',storeId:'race',declarations:manifest,policy},'open-known'));
try{
  const bound=take(store.bind(definition));
  const run=take(store.createRun(bound,'same-request',23n));
  console.log(JSON.stringify({pid:process.pid,id:run.id,key:bound.key,phase:run.phase}));
}finally{store.close();}
