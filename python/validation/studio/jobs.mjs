// R05 and R06. Invoke with a compiled 0.11.11 index.js and an empty working directory.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { createInterface } from 'node:readline';
import { pathToFileURL, fileURLToPath } from 'node:url';
import { isDeepStrictEqual } from 'node:util';

const index = resolve(process.argv[2]);
const {ClientWorkflowStoreElement, DurableRebindManifest, executeDurableOperation} =
    await import(pathToFileURL(index));
const accepted = value => ({kind:'accepted',value});
const success = value => ({status:'COMPLETE',value});
function take(r) {
  assert.equal(r.kind,'accepted',r.code);
  return r.value;
}
function openStore(path, declarations, known, former) {
  const owner={id:'worker',hostId:'local',processId:process.pid,incarnationNonce:'worker-'+process.pid};
  const confirm=ok=>ok?accepted():{kind:'rejected',code:'SCOPE_DENIED'};
  const policy={
    authorize:r=>confirm(r.scope.kind==='app' && r.scope.id==='P'),
    currentOwner:()=>({...owner}),
    trustedNow:()=>accepted({sourceId:'logical',wallMs:known?1010:1000}),
    confirmContinuity:actual=>confirm(isDeepStrictEqual(actual,known)),
    confirmFormerStopped:previous=>confirm(isDeepStrictEqual(previous,former)),
    verifyCurrentness:async()=>accepted(),
    confirmExclusiveMaintenance:()=>confirm(false),
  };
  const opts={path,namespace:'P',storeId:'P-7',policy,declarations,limits:{busyTimeoutMs:2000}};
  return [take(ClientWorkflowStoreElement.open(opts,known?'open-known':'create-new')),owner];
}

const text={id:'text',version:1,encode:String,
  decode:v=>typeof v==='string'?accepted(v):{kind:'rejected',code:'CODEC_INVALID'}};
function definition(manifest,name,continuations,next,operationRecovery) {
  const pin={definitionId:name,version:'1',packageId:'studio',packageDigest:'a'.repeat(64),
      schemaVersion:1,codecId:text.id,codecVersion:1,codecManifestDigest:'0'.repeat(64)};
  const d={
    pin,input:text,state:text,output:text,manifest,memory:{},
    limits:{maxCalls:40,maxSteps:60,maxDepth:4},
    control:()=>({
      limits:{maxWork:4e6,maxActiveMs:5000,maxWallMs:10000,maxSettlementMs:500,
        maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
      knowledge:{maxItems:10,equal:Object.is,
        current:()=>({epoch:0,context:{scope:name,revisions:new Map()}})},
      current:()=>true,
    }),
    completion:{goal:name,requiredKnowledge:[],terminalReads:0,validate:()=>success()},
    initialize:state=>({next,state}),continuations,
    ...(operationRecovery?{operationRecovery}:{}),
  };
  pin.codecManifestDigest=take(DurableRebindManifest.definitionDigest(d));
  return d;
}

async function handoff(path,available) {
  const effects={dispatches:0,reads:0}, receipts=new Map(), first=[];
  let active=false;
  const adapter={
    providerId:'offline',adapterId:'handoff',adapterPin:'v1',input:text,
    descriptor:text,output:text,replay:'never',resourceNamespace:()=> 'P',resourceKey:String,
    makeReadback:ref=>ref.operationId,
    dispatch:async(ref,key)=>{
      effects.dispatches++;
      receipts.set(ref.operationId,'receipt:'+key);
      throw Error('lost receipt');
    },
    readback:async({original,descriptor})=>{
      effects.reads++;
      return active && original.operationId===descriptor && receipts.has(descriptor)
        ? success(receipts.get(descriptor))
        : {status:'UNKNOWN',reason:{code:'UNAVAILABLE',message:'no authority'}};
    },
    classify:({original},result)=>result.status==='COMPLETE'
      ? accepted({kind:'committed',operationId:original.operationId,receiptRef:result.value})
      : {kind:'unknown',code:'PROVIDER_UNKNOWN'},
  };
  const manifest=DurableRebindManifest.declare(r=>r.operation(adapter));
  const d=definition(manifest,'handoff',{
    send:async(ctx,state)=>{
      first.push((await executeDurableOperation(ctx.root,'handoff',state,adapter)).status);
      return {kind:'unknown',next:'send',state,reason:'lost receipt'};
    },
    reconcile:async(ctx,state)=>({kind:'complete',
      outcome:await executeDurableOperation(ctx.root,'handoff',state,adapter)}),
  },'send',{send:{slot:'handoff',resume:'reconcile'}});
  let [store]=openStore(path,manifest);
  try {
    const known=take(store.inspectIdentity());
    let flow=take(store.bind(d));
    const job=take(await flow.start('k1','k1')),duplicate=take(await flow.start('k1','k1'));
    const {id}=job;
    assert.notEqual((await flow.resume(id,job.revision)).kind,'accepted');
    assert.equal(take(flow.readResult(id)).outcome,undefined);
    take(store.close());
    [store]=openStore(path,manifest,known);
    flow=take(store.bind(d));
    active=available;
    const proof=await store.observeOperation(receipts.keys().next().value);
    const view=take(store.inspect(id));
    if (proof.kind==='accepted') assert.equal(take(await flow.resume(id,view.revision)).phase,'SUCCEEDED');
    else {
      assert.equal(proof.kind,'unknown');
      assert.notEqual((await flow.resume(id,view.revision)).kind,'accepted');
      assert.deepEqual(take(store.inspect(id)),view);
    }
    const prior=take(flow.readResult(id));
    const retry=take(await flow.start('k1:attempt:2','k1'));
    assert.notEqual(retry.id,id);
    assert.deepEqual(first,['UNKNOWN']);
    return [
      {status:prior.outcome?.status??first[0],receipt:prior.outcome?.value??null,
        attempts:take(store.list(5)).records.length,priorVisible:isDeepStrictEqual(prior,take(flow.readResult(id)))},
      {sameRun:isDeepStrictEqual(job,duplicate),initial:first[0],observation:proof.value?.kind??proof.code,
        retry:retry.phase,published:prior.outcome!==undefined},effects,
    ];
  } finally { take(store.close()); }
}

const full={weights:'w7',optimizer:'opt7',scheduler:'lr7',randomState:'rng7',
  scaler:'amp7',cursor:700,step:7,seed:0};
function hasFullState(snapshot) {
  return Object.entries(full).every(([key,value])=>snapshot[key]===value);
}
function checkpoint() {
  const effects={verified:0,resumed:0};
  const source={id:'snapshot',pin:'snapshot-7',
    codec:{id:'state',version:1,encode:v=>({...v}),decode:v=>accepted({...v})},
    verify:async e=>{
      effects.verified++;
      return accepted({value:e.payload,sourceRevision:'7',evidenceRef:'P:7'});
    },
  };
  const manifest=DurableRebindManifest.declare(r=>r.wait(source));
  const d=definition(manifest,'restore',{
    wait:async(_,state)=>({kind:'wait',next:'inspect',state,businessStatus:'WAIT',
      wait:{kind:'external-job',sourceId:'snapshot',correlation:'P:7',decisionKey:'restore',
        prompt:{project:'P'},inputCodecId:'state',dueAt:1005,expiresAt:1500}}),
    inspect:async ctx=>{
      effects.resumed++;
      const snapshot=take(ctx.acceptedWait(source)).value;
      const exact=hasFullState(snapshot);
      return {kind:'complete',outcome:success(exact?'EXACT_RESUME':'WARM_START')};
    },
  },'wait');
  return [manifest,d,effects];
}

async function worker(config) {
  const [manifest,d,effects]=checkpoint();
  const [store]=openStore(config.path,manifest,config.known,config.former);
  try {
    const flow=take(store.bind(d));
    const input=createInterface({input:process.stdin});
    process.stdout.write('ready\n');
    const {value}=await input[Symbol.asyncIterator]().next();
    input.close();
    assert.equal(value,'go');
    const result=await flow.resume(config.id,config.revision);
    process.stdout.write(JSON.stringify([result.value?.phase??result.code,effects.resumed])+'\n');
  } finally { take(store.close()); }
}

async function race(config) {
  const children=Array.from({length:2},()=>{
    const proc=spawn(process.execPath,[fileURLToPath(import.meta.url),index,JSON.stringify(config)],
      {stdio:['pipe','pipe','inherit'],timeout:40000});
    const lines=createInterface({input:proc.stdout})[Symbol.asyncIterator]();
    const exit=new Promise((resolve,reject)=>{
      proc.once('error',reject);
      proc.once('exit',code=>resolve(code));
    });
    return {proc,lines,exit};
  });
  try {
    for (const child of children) assert.equal((await child.lines.next()).value,'ready');
    for (const child of children) child.proc.stdin.end('go\n');
    return await Promise.all(children.map(async({lines,exit})=>{
      const {value}=await lines.next();
      assert.equal(await exit,0);
      return JSON.parse(value);
    }));
  } finally {
    for (const child of children) if (child.proc.exitCode===null) child.proc.kill();
  }
}

async function restore(path,payload) {
  const [manifest,d,effects]=checkpoint();
  let [store,former]=openStore(path,manifest);
  try {
    const known=take(store.inspectIdentity());
    let flow=take(store.bind(d));
    const {id}=take(await flow.start('restore','P:7'));
    const waiting=take(await flow.resume(id,0));
    assert.equal(waiting.phase,'WAITING');
    take(store.close());
    [store]=openStore(path,manifest,known);
    flow=take(store.bind(d));
    const due=take(store.listDue(5)).records;
    const readOnly=isDeepStrictEqual(waiting,take(store.inspect(id)));
    const event={waitId:due[0].waitId,eventId:'P:restore:7',expectedRevision:waiting.revision,
      correlation:'P:7',sourceId:'snapshot',decisionKey:'restore',expectedControlRevision:0,payload};
    const result=take(await flow.resolveWait(id,event));
    const replay=take(await flow.resolveWait(id,event));
    const consumedOnce=isDeepStrictEqual(result,replay)&&result.revision===waiting.revision+1;
    take(store.close());
    const outcomes=await race({path,id,revision:result.revision,known,former});
    [store]=openStore(path,manifest,known);
    const answer=take(take(store.bind(d)).readResult(id)).outcome.value;
    effects.resumed+=outcomes.reduce((total,row)=>total+row[1],0);
    return [answer,{due:due.length,readOnly,consumedOnce,race:outcomes.map(row=>row[0]).sort()},effects];
  } finally { take(store.close()); }
}

if (process.argv[3]) {
  await worker(JSON.parse(process.argv[3]));
} else {
  const dir=mkdtempSync(join(tmpdir(),'studio-jobs-'));
  try {
    for (const key of Object.keys(full)) {
      const incomplete={...full};
      delete incomplete[key];
      assert.equal(hasFullState(incomplete),false);
    }
    const report={};
    for (const [key,run,cases] of [['R05',handoff,[true,false]],['R06',restore,[{weights:'w7'},full]]]) {
      const rows=[];
      for (const [i,arg] of cases.entries()) rows.push(await run(join(dir,key+'-'+i+'.db'),arg));
      report[key]=Object.fromEntries(['domain','sdk','effects'].map((name,i)=>[name,rows.map(r=>r[i])]));
    }
    process.stdout.write(JSON.stringify(report)+'\n');
  } finally { rmSync(dir,{recursive:true,force:true}); }
}
