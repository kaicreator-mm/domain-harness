// D03. Run with Node 24 against a clean, built checkout of the SHA below.
// node record.mjs /path/to/ts-checkout > reference.jsonl
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { observe, buildRecord, toLine } from '../../../validation/oracle/ts/record.mjs';
import { encode } from '../../../validation/oracle/ts/tagged.mjs';

const sha = '7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5';
const sdk = await import(pathToFileURL(join(process.argv[2], 'packages/domain-harness/dist/index.js')));
const { ClientWorkflowStoreElement, DurableRebindManifest } = sdk;
function take(reply) {
  if (reply.kind !== 'accepted') throw Error(reply.code);
  return reply.value;
}

// The approval and quantity fixture follows packages/domain-harness/tests/core/durable-wait.test.ts.
const quantity = {
  id: 'quantity', version: 1, encode: n => n.toString(),
  decode: n => typeof n === 'string' && /^[1-9]\d*$/.test(n)
    ? {kind:'accepted', value:BigInt(n)} : {kind:'rejected', code:'CODEC_INVALID'},
};
const decision = {
  id: 'decision', version: 1, encode: v => ({...v}),
  decode: v => typeof v?.approved === 'boolean' && typeof v.approver === 'string'
    ? {kind:'accepted', value:{...v}} : {kind:'rejected', code:'CODEC_INVALID'},
};
function definition(manifest, definitionId, continuations, next) {
  const d = {
    pin: {definitionId, version:'1', packageId:'run-fixtures', packageDigest:'a'.repeat(64),
      schemaVersion:1, codecId:'quantity', codecVersion:1, codecManifestDigest:'0'.repeat(64)},
    input:quantity, state:quantity, output:quantity, memory:{}, manifest,
    limits:{maxCalls:40, maxSteps:60, maxDepth:4},
    control:()=>({
      limits:{maxWork:1e6, maxActiveMs:5000, maxWallMs:5000, maxSettlementMs:100,
        maxNoProgress:5, maxEvents:100, maxActiveScopes:4},
      knowledge:{maxItems:10, equal:Object.is,
        current:()=>({epoch:0, context:{scope:definitionId, revisions:new Map()}})},
      current:()=>true,
    }),
    completion:{goal:definitionId, requiredKnowledge:[], terminalReads:0,
      validate:()=>({status:'COMPLETE', value:undefined})},
    initialize:state=>({next,state}), continuations,
  };
  d.pin.codecManifestDigest = take(DurableRebindManifest.definitionDigest(d));
  return d;
}

async function run(_, [amount]) {
  const counts = {verifications:0, decideRuns:0};
  const source = {id:'manager', pin:'manager-v1', codec:decision, verify:async e=>{
    counts.verifications++;
    const d = decision.decode(e.payload);
    if (d.kind!=='accepted' || d.value.approver!=='manager-a' || e.decisionKey!=='approve')
      return {kind:'rejected', code:'WAIT_MISMATCH'};
    return {kind:'accepted', value:{value:d.value, sourceRevision:'mgr:manager-a', evidenceRef:'ticket-42'}};
  }};
  const manifest = DurableRebindManifest.declare(r=>r.wait(source));
  const complete = value=>({kind:'complete', outcome:{status:'COMPLETE',value}});
  const simple = definition(manifest, 'immediate', {finish:async (_,v)=>complete(v)}, 'finish');
  const root = definition(manifest, 'owner-catalog', {
    request:async (_,state)=>({kind:'wait', next:'decide', state, businessStatus:'ASK',
      wait:{kind:'approval', sourceId:'manager', correlation:'raise-approval', decisionKey:'approve',
        inputCodecId:'decision', prompt:{ask:'approve raise', amount:String(state)}}}),
    decide:async (ctx,v)=>{
      counts.decideRuns++;
      return complete(take(ctx.acceptedWait(source)).value.approved ? v*10n : v);
    }
  }, 'request');
  const event = (waitId, expectedRevision, approved, who)=>({
    waitId, expectedRevision, eventId:'evt-'+who, correlation:'raise-approval', sourceId:'manager',
    decisionKey:'approve', expectedControlRevision:0, payload:{approved, approver:who}
  });
  const dir = mkdtempSync(join(tmpdir(),'dh-oracle-'));
  let known, store, canRead = true;
  const ok = ()=>({kind:'accepted', value:undefined});
  const opts = {
    path:join(dir,'oracle.db'), namespace:'test-app', storeId:'store-1', declarations:manifest,
    policy:{
      authorize:r=>r.action==='read'&&!canRead ? {kind:'rejected', code:'SCOPE_DENIED'} : ok(),
      currentOwner:()=>({id:'worker', hostId:'here', processId:process.pid, incarnationNonce:'first'}),
      confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?ok():{kind:'rejected',code:'RESTORE_UNPROVEN'},
      trustedNow:()=>({kind:'accepted',value:{wallMs:Date.now(),sourceId:'test'}}),
      verifyCurrentness:async()=>ok(), confirmExclusiveMaintenance:ok,
      confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_BUSY'}),
    }
  };
  const ids = new Map(), rows = [];
  function normalize(v,k) {
    if (['id','rootId','runId','waitId'].includes(k)) {
      if (typeof v !== 'string' || !v) throw Error('invalid id');
      if (!ids.has(v)) ids.set(v, (k==='waitId'?'wait-':'run-')+(ids.size+1));
      return ids.get(v);
    }
    if (Array.isArray(v)) return v.map(x=>normalize(x));
    if (v && typeof v==='object')
      return Object.fromEntries(Object.keys(v).sort().map(key=>[key,normalize(v[key],key)]));
    return v;
  }
  const trace = (name,reply)=>{rows.push({name,reply:normalize(reply)}); return reply;};
  try {
    store = take(ClientWorkflowStoreElement.open(opts,'create-new'));
    known = take(store.inspectIdentity());
    for (const def of [simple, root]) {
      let b = take(store.bind(def));
      const key = def.pin.definitionId;
      trace('definition', def.pin);
      const c = take(trace('start', await b.start(key, amount)));
      const id = c.id;
      trace('repeat', await b.start(key, amount));
      trace('conflict', await b.start(key, amount + 1n));
      trace('stale', await b.resume(id, c.revision + 10));
      trace('earlyResult', b.readResult(id));
      const [first, second] = await Promise.all([b.resume(id, c.revision), b.resume(id, c.revision)]);
      let r = take(trace('resume', first));
      trace('race', second);
      if (def === root) {
        trace('blocked', await b.resume(id, r.revision));
        const w = take(trace('pending', b.listPendingWaits(id, 10))).records[0];
        trace('due', store.listDue(10));
        const {waitId, publicationRevision: pub} = w;
        for (const rev of [pub + 1, pub, pub]) {
          trace('publicationAck', b.acknowledgeWaitPublication(id, waitId, rev));
        }
        trace('published', b.pendingWait(id, waitId));
        const good = event(waitId, r.revision, true, 'manager-a');
        const bad = event(waitId, r.revision, true, 'manager-b');
        const conflict = event(waitId, r.revision, false, 'manager-a');
        for (const e of [bad, good, good, conflict]) {
          const a = trace('resolve', await b.resolveWait(id, e));
          if (a.kind === 'accepted') r = a.value;
        }
        trace('consumed', b.listPendingWaits(id, 10));
        take(store.close());
        store = take(trace('reopen', ClientWorkflowStoreElement.open(opts, 'open-known')));
        b = take(store.bind(def));
        r = take(trace('resumeAfterWait', await b.resume(id, r.revision)));
        trace('after', b.listPendingWaits(id, 10));
      }
      trace('terminalResume', await b.resume(id, r.revision));
      const result = take(trace('result', b.readResult(id)));
      canRead = false;
      trace('revoked', b.readResult(id));
      canRead = true;
      const rr = result.resultRevision;
      for (const rev of [rr + 1, rr, rr]) {
        trace('resultAck', b.acknowledgeResult(id, rev));
      }
      trace('readAfterAck', b.readResult(id));
      trace('lateRepeat', await b.start(key, amount));
    }
    trace('counts',counts);
    return rows;
  } finally {
    store?.close();
    rmSync(dir,{recursive:true,force:true});
  }
}
const scenario = {case:'durable-approval', input:[encode(12n)], run};
const expected = await observe(scenario, sdk);
if (expected.kind !== 'return') throw Error(JSON.stringify(expected));
process.stdout.write(toLine(buildRecord(scenario,'durable',expected,null,sha)));
