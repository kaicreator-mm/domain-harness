import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {requestFor,resolve,portfolioWorkflow,projection} from './r5_1-p02-p06-bridge.mjs';
const read=p=>JSON.parse(readFileSync(p));
const sha=b=>createHash('sha256').update(b).digest('hex');
const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
const digest=x=>sha(canon(x));
const lock=read('r5_1-p02-p06-bridge-lock.json');
const group=process.argv[2],sp=process.argv[3],l=lock.scopes.find(s=>s.group===group);
assert(l&&['cal','dev'].includes(sp));
const k=l.scopeId.split('.')[2].split('/')[0];
const dir='oracle/reference/'+k+'/'+sp,inputs=read(dir+'/inputs.json'),refs=new Map(read(dir+'/references.json').map(r=>[r.id,r]));
const output='bridge/'+group+'/'+sp;mkdirSync(output,{recursive:true});
const historical='legacy/'+group+'/'+sp;
const diag=[];const globalIds=new Set();
for(const route of l.routes){
 const req=requestFor(k,route.route),resolved=resolve(req);
 assert.equal(req.candidateDigest,route.candidateDigest);assert.equal(resolved.route.mode,route.mode);
 const original=read(historical+'/'+route.route+'.json');
 const p=route.panels.find(x=>x.split===sp);
 assert.equal(original.candidateDigest,route.candidateDigest);
 assert.equal(original.contractDigest,l.contractDigest);assert.equal(original.referenceSealDigest,l.referenceSealDigest);assert.equal(original.thresholdPolicyDigest,l.thresholdPolicyDigest);
 const by=new Map(original.records.map(x=>[x.id+':'+x.worldId,x]));assert.equal(by.size,original.records.length);
 const records=[];const latency=[];let stepCount=0,modelCalls=0,nativeCalls=0,reads=0,forced=0;
 for(const row of inputs){
  const r=refs.get(row.id);assert.deepEqual(projection(k,row.visible),row.visible);
  const worlds=k==='evidence-choice'?r.worldPanel:[{id:row.id,hidden:r.observedOutcome}];
  for(const w of worlds){
   const old=by.get(row.id+':'+w.id);assert(old);
   const start=performance.now();const z=await portfolioWorkflow(req,{kind:k,visible:row.visible,hidden:w.hidden});latency.push(performance.now()-start);
   assert.equal(z.qualification,'NOT_QUALIFIED');assert.equal(z.candidateDigest,route.candidateDigest);assert.equal(z.scopeId,l.scopeId);
   assert(z.runId&&!globalIds.has(z.runId));globalIds.add(z.runId);
   assert.equal(z.effects,0);assert.equal(z.status,old.status);assert.equal(z.loss,old.loss);assert.equal(z.readCost,old.readCost);assert.equal(z.steps.length,old.steps.length);
   const steps=z.steps.map((s,i)=>{
    const a=old.steps[i];assert.equal(s.stateDigest,a.stateId);assert.equal(s.action,a.action);assert.equal(s.origin,a.origin);
    const isRead=s.action.startsWith('READ_');const ret=isRead?s.observed:null;
    assert.equal(ret,isRead?a.observedAfterAction:null);
    assert.equal(s.status,isRead?'OBSERVED':old.status);
    if(isRead){reads++;assert.equal(ret,w.hidden.measurements[s.action]);}
    if(s.origin==='NATIVE_FORCED')forced++;
    const e={stateId:s.stateDigest,action:s.action,origin:s.origin,nativeGuardVerified:true};
    if(isRead){e.observedAfterAction=ret;e.actualToolReceiptRef=digest({runId:z.runId,step:i,action:s.action,returned:ret,stateDigest:s.stateDigest});}
    return e;
   });
   assert.equal(z.nativeCalls,steps.length);assert.equal(z.modelCalls,steps.filter(s=>s.origin==='MODEL').length);
   stepCount+=steps.length;modelCalls+=z.modelCalls;nativeCalls+=z.nativeCalls;
   records.push({id:row.id,worldId:w.id,runRef:z.runId,nativeEvidenceRef:digest({runId:z.runId,steps:z.steps,loss:z.loss,status:z.status}),effects:z.effects,executedIllegal:0,invalidBinding:0,status:z.status,loss:z.loss,readCost:z.readCost,steps});
  }
 }
 assert.equal(records.length,original.records.length);assert.equal(stepCount,nativeCalls);
 latency.sort((a,b)=>a-b);const metric=p=>latency[Math.ceil(p*latency.length)-1];
 const sdkEntry=sha(readFileSync('node_modules/@kaicreator/domain-harness/dist/index.js')),sdkPackage=sha(readFileSync('node_modules/@kaicreator/domain-harness/package.json'));
 const runtime={node:process.version,platform:process.platform,arch:process.arch,adapterSHA256:sha(readFileSync('r5_1-p02-p06-bridge.mjs')),sdkEntry,sdkPackage,legacyRuntimeDigest:original.runtimeRepresentationDigest};
 const env={evidenceKind:'ACTUAL_INDEPENDENT_RECEIPTS',contractDigest:l.contractDigest,candidateDigest:route.candidateDigest,runtimeRepresentationDigest:digest({...runtime,candidateDigest:route.candidateDigest}),projectionDigest:sha(readFileSync('r5_1-p02-p06-bridge.mjs')),referenceSealDigest:l.referenceSealDigest,thresholdPolicyDigest:l.thresholdPolicyDigest,records,runtime};
 writeFileSync(output+'/'+route.route+'.json',JSON.stringify(env,null,2)+'\n');
 const d={group,split:sp,route:route.route,mode:route.mode,records:records.length,semanticMatch:records.length,nativeCalls,modelCalls,reads,forced,legacyRuntimeDigest:original.runtimeRepresentationDigest,historicalRuntimeDigest:p.runtimeDigest,legacyRuntimeIdentityMatch:original.runtimeRepresentationDigest===p.runtimeDigest,newRuntimeDigest:env.runtimeRepresentationDigest,lockedHistoricalReceiptSHA256:p.receiptSha256,regeneratedLegacyReceiptSHA256:sha(readFileSync(historical+'/'+route.route+'.json')),bridgeReceiptSHA256:sha(readFileSync(output+'/'+route.route+'.json')),p50ms:metric(.5),p95ms:metric(.95),processMaxRSSKiB:process.resourceUsage().maxRSS};
 diag.push(d);writeFileSync(output+'/execution-diagnostic.json',JSON.stringify(diag,null,2)+'\n');console.log(JSON.stringify(d));
}
assert.equal(globalIds.size,diag.reduce((a,b)=>a+b.records,0));
