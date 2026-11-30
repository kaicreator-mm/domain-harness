import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, realpathSync, rmSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { ClientWorkflowStoreElement, DurableWorkflowElement, DurableRebindManifest, defaultDurableStoreLimits, createWorkflowSlot } from '@kaicreator/domain-harness';

// 只用公开生成数据合同和标准库，不能从实际包出口推导预期。
function canonical(v) {
  if (v===null||typeof v!=='object') return JSON.stringify(v);
  if (Array.isArray(v)) return '['+v.map(canonical).join(',')+']';
  return '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
}
const digest=(domain,v)=>createHash('sha256').update(domain+'\0').update(canonical(v)).digest('hex');
const ok=value=>({kind:'accepted',value});
const deny=code=>({kind:'rejected',code});
const take=r=>{assert.equal(r.kind,'accepted',r.code);return r.value;};
const dir=realpathSync(mkdtempSync(join(tmpdir(),'dh-installed-t01-')));
const stores=[];
try {
  for(const name of ['catalog','maintenance']){
    const path=join(dir,name+'.sqlite');
    const codec={id:name+'-quantity',version:1,encode:v=>v.toString(),
      decode:v=>typeof v==='string'&&/^[1-9]\d*$/.test(v)?ok(BigInt(v)):deny('CODEC_INVALID')};
    const slot=createWorkflowSlot(name+'-slot',v=>typeof v==='bigint'&&v>0n);
    const declaration={key:name+'-slot',slot,codec};
    const manifest=DurableRebindManifest.declare(r=>r.slot(declaration));
    const cd={id:codec.id,version:1};
    const manifestDigest=digest('dh-rebind-manifest-v1',[{kind:'slot',key:declaration.key,descriptor:{key:declaration.key,slotId:slot.id,codec:cd}}]);
    const pin={definitionId:name+'-plan',version:'1',packageId:'installed-probe',packageDigest:'a'.repeat(64),schemaVersion:1,codecId:codec.id,codecVersion:1};
    const limits={maxCalls:10,maxSteps:15,maxDepth:4};
    let calls=0,known,permit=true;
    const def={pin:{...pin,codecManifestDigest:digest('dh-definition-codec-manifest-v1',{...pin,manifest:manifestDigest,
      input:cd,state:cd,output:cd,memory:[],continuations:['finish'],limits,durableLimits:{},
      completion:{goal:name,required:[],terminalReads:0,hasObserver:false}})},input:codec,state:codec,output:codec,memory:{},manifest,limits,
      control:()=>({limits:{maxWork:1000000,maxActiveMs:1000,maxWallMs:5000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
        knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:0,context:{scope:name,revisions:new Map()}})},current:()=>true}),
      completion:{goal:name,requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},
      initialize:v=>({next:'finish',state:v*(name==='catalog'?7n:24n)}),
      continuations:{finish:async(_ctx,v)=>{calls++;return {kind:'complete',outcome:{status:'COMPLETE',value:v}}}}};
    const policy={authorize:()=>permit?ok(undefined):deny('SCOPE_DENIED'),
      currentOwner:()=>({id:name,hostId:'local',processId:process.pid,incarnationNonce:name}),
      trustedNow:()=>ok({wallMs:1000,sourceId:'clock'}),
      confirmContinuity:i=>known&&canonical(i)===canonical(known)?ok(undefined):deny('RESTORE_UNPROVEN'),
      confirmExclusiveMaintenance:()=>ok(undefined),confirmFormerStopped:()=>deny('OWNER_UNPROVEN'),
      verifyCurrentness:async()=>deny('RESTORE_UNPROVEN')};
    const options={path,namespace:name,storeId:name,declarations:manifest,policy};
    const defaults=defaultDurableStoreLimits();assert.ok(Object.isFrozen(defaults));assert.equal(defaults.maxRecordBytes,65536);
    const invalid=ClientWorkflowStoreElement.open({...options,limits:{maxCheckpointBytes:600000000,maxLocalMemoryBytes:600000000,maxPayloadBytes:1500000000,maxPhysicalBytes:2000000000}},'create-new');
    assert.deepEqual(invalid,deny('BOUND_EXCEEDED'));
    for(const suffix of ['','-wal','-shm','-journal']) assert.equal(existsSync(path+suffix),false);
    let store=take(ClientWorkflowStoreElement.open(options,'create-new'));stores.push(store);
    const p=take(store.inspectLimits());
    known={path,namespace:name,storeId:name,generation:0,manifestDigest,policyRevision:p.revision,policyDigest:p.digest};
    const bound=take(store.bind(def));assert.ok(bound instanceof DurableWorkflowElement);
    const run=take(await bound.start('request',3n));assert.equal(run.phase,'CREATED');
    assert.equal(take(await bound.start('request',3n)).id,run.id);
    assert.equal((await bound.start('request',4n)).kind,'rejected');
    assert.equal(take(store.list(2)).records.length,1);
    assert.equal(calls,0);
    take(store.close());
    store=take(ClientWorkflowStoreElement.open(options,'open-known'));stores.push(store);
    assert.deepEqual(take(store.inspect(run.id)),run);
    permit=false;assert.deepEqual(store.inspect(run.id),deny('SCOPE_DENIED'));permit=true;
    take(store.close());
  }
  for(const name of ['durable-store','durable-codec','durable-admission','durable-run']) {
    await assert.rejects(import('@kaicreator/domain-harness/dist/'+name+'.js'),{code:'ERR_PACKAGE_PATH_NOT_EXPORTED'});
  }
} finally {
  for(const store of stores) store.close();
  rmSync(dir,{recursive:true,force:true});
}
console.log('T01_DURABLE_ROOT_PASS');
