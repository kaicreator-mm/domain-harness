import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { realpathSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createHash } from 'node:crypto';
import { DatabaseSync } from '@photostructure/sqlite';
import { ClientWorkflowStoreElement,DurableRebindManifest,executeDurableOperation,validateArtifactReference } from '@kaicreator/domain-harness';
import type { DurableReply,DurableValueCodec,DurableWorkflowDefinition,KnownStoreIdentity,StoreOptions,OperationAdapter,StandardJsonValue } from '@kaicreator/domain-harness';
import { CatalogElement } from '../../../../../../examples/qualification/media-archive/catalog.js';
import type { Receipt } from '../../../../../../examples/qualification/media-archive/catalog.js';
import { FixityElement,ImageElement,policy } from '../../../../../../examples/qualification/media-archive/media.js';
import type { Asset } from '../../../../../../examples/qualification/media-archive/archive.js';
const take=<T,>(r:DurableReply<T>):T=>{if(r.kind!=='accepted')throw Error(r.code);return r.value;};
const ok=<T,>(value:T):DurableReply<T>=>({kind:'accepted',value});
function canonical(v:unknown):string {
  if(v===null||typeof v==='string'||typeof v==='boolean'||typeof v==='number')return JSON.stringify(v);
  if(Array.isArray(v))return '['+v.map(canonical).join(',')+']';
  if(typeof v!=='object')throw Error('NON_JSON');
  const o=v as Record<string,unknown>;return '{'+Object.keys(o).sort().map(k=>JSON.stringify(k)+':'+canonical(o[k])).join(',')+'}';
}
const hash=(domain:string,v:unknown)=>createHash('sha256').update(domain+'\0').update(canonical(v)).digest('hex');
const string:DurableValueCodec<string>={id:'media-string',version:1,encode:v=>v,decode:v=>typeof v==='string'&&v.length?ok(v):{kind:'rejected',code:'CODEC_INVALID'}};
const descriptor=<T extends object>(id:string,expected:T):DurableValueCodec<T>=>({id,version:1,encode:v=>JSON.parse(canonical(v)) as StandardJsonValue,decode:v=>canonical(v)===canonical(expected)?ok(expected):{kind:'rejected',code:'CODEC_INVALID'}});

for(const recovery of [false,true])test(recovery?'T03e: public media original-operation recovery and verified artifact completion':'T03d: public media registration and current artifact readback across reopen',async()=>{
  const dir=await mkdtemp(join(tmpdir(),'dh-media-durable-')),path=join(realpathSync(dir),'client.sqlite'),storage=join(dir,'storage');
  const catalog=new CatalogElement(join(dir,'catalog.sqlite'),storage),fixity=new FixityElement(),image=new ImageElement();
  const originalPath=join(dir,'original.png'),derivativePath=join(dir,'access.png');let store:ClientWorkflowStoreElement|undefined;
  try{
    await writeFile(originalPath,Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jY1sAAAAASUVORK5CYII=','base64'));
    await image.derive(originalPath,derivativePath,policy);
    const asset:Asset={original:await fixity.digest(originalPath,policy.maxBytes),derivative:await fixity.digest(derivativePath,policy.maxBytes),source:await image.inspect(originalPath),output:await image.inspect(derivativePath),revision:policy.revision,originalPath,derivativePath};
    const tenant='archive',original={tenant,original:asset.original,derivative:asset.derivative,revision:asset.revision,source:asset.source,output:asset.output},receipt={...original,duplicate:true};
    let dispatches=0,observations=0,verifications=0,steps=0,initialCalls=0,recoveryCalls=0,descriptors=0,available=!recovery,error:unknown;const known:{value?:KnownStoreIdentity}={};
    const dc=descriptor('media-original',original),oc=descriptor<Receipt>('media-receipt',receipt);
    const adapter:OperationAdapter<string,typeof original,Receipt>={providerId:'media-archive',adapterId:'register',adapterPin:'media-archive-v1',input:string,descriptor:dc,output:oc,replay:'never',resourceNamespace:()=>tenant,resourceKey:v=>v,makeReadback:(_ref,v)=>{descriptors++;assert.equal(v,asset.original);return original;},
      dispatch:async(ref,v)=>{dispatches++;assert.equal(v,asset.original);const db=new DatabaseSync(path,{readOnly:true});try{assert.equal(db.prepare('SELECT fence_active FROM dh_operation WHERE operation_id=?').get(ref.operationId)?.fence_active,1);}finally{db.close();}return catalog.register(tenant,asset,true);},
      readback:async value=>{observations++;assert.deepEqual(value.descriptor,original);return available?catalog.readback(value.descriptor.tenant,value.descriptor.original):{status:'UNKNOWN',reason:{code:'UNAVAILABLE',message:'Authority temporarily unavailable'}};},
      classify:(value,result)=>result.status==='COMPLETE'&&canonical(result.value)===canonical(receipt)&&canonical(value.descriptor)===canonical(original)?ok({kind:'committed',operationId:value.original.operationId,receiptRef:asset.original}):{kind:'unknown',code:'PROVIDER_UNKNOWN'}};
    const manifest=DurableRebindManifest.declare(r=>r.operation(adapter)),cd=(c:{id:string;version:number})=>({id:c.id,version:c.version});
    const manifestDigest=hash('dh-rebind-manifest-v1',[{kind:'operation',key:JSON.stringify([adapter.providerId,adapter.adapterId]),descriptor:{providerId:adapter.providerId,adapterId:adapter.adapterId,adapterPin:adapter.adapterPin,input:cd(string),descriptor:cd(dc),output:cd(oc),replay:adapter.replay}}]);
    const pin={definitionId:'media-durable',version:'1',packageId:'media-fixture',packageDigest:'a'.repeat(64),schemaVersion:1,codecId:string.id,codecVersion:1};
    const limits={maxCalls:40,maxSteps:60,maxDepth:2};
    const recoveryDeclaration={finish:{slot:'register',resume:'recover' as const}};
    const digest=hash('dh-definition-codec-manifest-v1',{...pin,manifest:manifestDigest,input:cd(string),state:cd(string),output:cd(string),memory:[],continuations:['finish','recover'],...(recovery?{operationRecovery:recoveryDeclaration}:{}),limits,durableLimits:{},completion:{goal:'media-register',required:[],terminalReads:0,hasObserver:false}});
    type MediaDefinition=DurableWorkflowDefinition<string,Record<never,never>,string,string,'finish'|'recover'>;
    const handle:MediaDefinition['continuations']['finish']=async(ctx,v)=>{

      try{
        steps++;assert.equal(v,recovery||steps===1?asset.original:'registered');
        const registered=await executeDurableOperation(ctx.root,'register',asset.original,adapter);
        if(recovery&&steps===1){assert.equal(registered.status,'UNKNOWN');return {kind:'complete',outcome:{status:'FAILED',reason:{code:'UNAVAILABLE',message:'Authority unavailable'}}};}
        assert.equal(registered.status,'COMPLETE');if(registered.status!=='COMPLETE')throw Error('REGISTER');assert.deepEqual(registered.value,receipt);
        const verified=await validateArtifactReference(ctx.root,{id:'asset:'+ctx.run.id,owner:{kind:'app',id:'media'},runId:ctx.run.id,occurrenceId:ctx.root.scopeId,resourceKind:'media-access',version:asset.revision,digest:asset.derivative},async ref=>{
          verifications++;const actual=await catalog.readback(tenant,asset.original);
          if(actual.status!=='COMPLETE'||actual.value.revision!==ref.version||actual.value.derivative!==ref.digest)return {kind:'unknown',code:'ARTIFACT_STALE'};
          return ok(actual.value.derivative);
        });assert.equal(take(verified),asset.derivative);
        return !recovery&&steps===1?{kind:'checkpoint',next:'finish',state:'registered'}:{kind:'complete',outcome:{status:'COMPLETE',value:take(verified)}};
      }catch(e){error=e;throw e;}
    };
    const definition:MediaDefinition={pin:{...pin,codecManifestDigest:digest},manifest,input:string,state:string,output:string,memory:{},limits,control:()=>({limits:{maxWork:4000000,maxActiveMs:3000,maxWallMs:5000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:0,context:{scope:'media',revisions:new Map()}})},current:()=>true}),completion:{goal:'media-register',requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},initialize:v=>({next:'finish',state:v}),...(recovery?{operationRecovery:recoveryDeclaration}:{}),continuations:{
      finish:(ctx,v)=>{initialCalls++;return handle(ctx,v);},
      recover:(ctx,v)=>{recoveryCalls++;return handle(ctx,v);}
    }};
    const options:StoreOptions={path,namespace:'media',storeId:'media-fixture',declarations:manifest,policy:{authorize:()=>ok(undefined),currentOwner:()=>({id:'media',hostId:'local',processId:process.pid,incarnationNonce:'one'}),trustedNow:()=>ok({wallMs:1000,sourceId:'clock'}),confirmContinuity:i=>known.value!==undefined&&canonical(i)===canonical(known.value)?ok(undefined):{kind:'rejected',code:'RESTORE_UNPROVEN'},confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),confirmExclusiveMaintenance:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'})}};
    store=take(ClientWorkflowStoreElement.open(options,'create-new'));const p=take(store.inspectLimits());known.value={path,namespace:options.namespace,storeId:options.storeId,generation:0,manifestDigest,policyRevision:p.revision,policyDigest:p.digest};
    let workflow=take(store.bind(definition));const start=take(await workflow.start('asset',asset.original));const first=await workflow.resume(start.id,start.revision);if(error)throw error;
    if(recovery)assert.notEqual(first.kind,'accepted');
    const suspended=recovery?take(store.inspect(start.id)):take(first);
    assert.equal(suspended.phase,'RUNNING');assert.equal(catalog.count(tenant),1);assert.equal(dispatches,1);assert.equal(observations,1);assert.equal(verifications,recovery?0:1);
    const db=new DatabaseSync(path,{readOnly:true});try{
      const artifacts=()=>db.prepare('SELECT * FROM dh_artifact WHERE run_id=?').all(start.id),ops=()=>db.prepare('SELECT * FROM dh_operation WHERE run_id=?').all(start.id);
      const before=artifacts(),operation=ops();assert.equal(before.length,recovery?0:1);if(!recovery)assert.equal(before[0]?.digest,asset.derivative);
      assert.equal(operation.length,1);assert.equal(operation[0]?.state,recovery?'uncertain':'settled');
      if(recovery){
        assert.equal(take(workflow.readResult(start.id)).outcome,undefined);
        available=true;assert.equal(take(await store.observeOperation(String(operation[0]?.operation_id))).kind,'committed');
        assert.deepEqual(take(store.inspect(start.id)),suspended);
      }
      take(store.close());store=take(ClientWorkflowStoreElement.open(options,'open-known'));workflow=take(store.bind(definition));const second=await workflow.resume(start.id,suspended.revision);if(error)throw error;assert.equal(take(second).phase,'SUCCEEDED');
      assert.equal(catalog.count(tenant),1);assert.equal(dispatches,1);assert.equal(observations,recovery?3:2);assert.equal(verifications,recovery?1:2);if(recovery){assert.equal(artifacts().length,1);assert.equal(artifacts()[0]?.digest,asset.derivative);}else assert.deepEqual(artifacts(),before);assert.equal(ops()[0]?.operation_id,operation[0]?.operation_id);assert.equal(ops()[0]?.fence_active,1);assert.deepEqual(take(workflow.readResult(start.id)).outcome,{status:'COMPLETE',value:asset.derivative});
      assert.equal(await fixity.digest(join(storage,tenant,asset.original,'access'),policy.maxBytes),asset.derivative);
      const result=take(workflow.readResult(start.id)),rev=result.resultRevision;assert.ok(rev!==undefined);
      assert.equal(workflow.acknowledgeResult(start.id,rev+1).kind,'rejected');assert.equal(ops()[0]?.fence_active,1);
      const originalId=String(ops()[0]?.operation_id);
      assert.equal(take(await store.observeOperation(originalId)).kind,'committed');assert.equal(observations,recovery?4:3);
      assert.deepEqual(take(workflow.readResult(start.id)),result);
      const ack=take(workflow.acknowledgeResult(start.id,rev));assert.equal(ack.delivery,'acknowledged');assert.equal(ack.revision,result.run.revision);
      assert.equal(ops()[0]?.fence_active,0);assert.equal(ops()[0]?.delivery,'acknowledged');
      assert.deepEqual(take(workflow.acknowledgeResult(start.id,rev)),ack);
      assert.deepEqual(take(workflow.readResult(start.id)),{...result,run:ack});
      assert.equal(take(await store.observeOperation(originalId)).kind,'committed');
      assert.equal(ops()[0]?.fence_active,0);assert.equal(dispatches,1);assert.equal(catalog.count(tenant),1);assert.equal(steps,2);assert.equal(initialCalls,recovery?1:2);assert.equal(recoveryCalls,recovery?1:0);assert.equal(descriptors,recovery?1:2);

    }finally{db.close();}
  }finally{store?.close();catalog.close();await rm(dir,{recursive:true,force:true});}
});
