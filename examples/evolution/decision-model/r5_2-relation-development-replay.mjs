// R5.2: original cal/dev only, actual SDK source-build replay. Not exact Node22 target qualification.
import {portfolioWorkflow,requestFor,projection} from './r5-dm1-portfolio-workflow.mjs';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
import assert from 'node:assert/strict';
const [root,out]=process.argv.slice(2);assert(root&&out);
const sha=x=>createHash('sha256').update(x).digest('hex');
const canonical=x=>Array.isArray(x)?'['+x.map(canonical).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}':JSON.stringify(x);
const digest=x=>sha(canonical(x)),read=n=>readFileSync(new URL(n,import.meta.url));
const handoff=JSON.parse(read('r5-dm1-relation-independent-bridge-handoff.json')),identity=handoff.identity;
const manifestRaw=readFileSync(join(root,'manifest.json')),policyRaw=readFileSync(join(root,'quality-policy.json'));
assert.equal(sha(manifestRaw),identity.referenceSealDigest);assert.equal(sha(policyRaw),identity.thresholdPolicyDigest);
const manifest=JSON.parse(manifestRaw);
const verified=p=>{const b=readFileSync(join(root,p));assert.equal(sha(b),manifest.files[p].sha256);return JSON.parse(b)};
for(const f of identity.files)assert.equal(sha(read(f.path)),f.sha256,f.path);
const simsrc=read('r5-br03-simulator.mjs').toString();
const sim=await import('data:text/javascript;base64,'+Buffer.from(simsrc.slice(simsrc.indexOf('function canonical('),simsrc.indexOf('export {generate'))+'\nexport {legal,step};').toString('base64'));
const kind='relation-candidate',runIds=new Set(),panels=[];
mkdirSync(out,{recursive:true});
const sdk=await import.meta.resolve('@kaicreator/domain-harness');
const runtime={node:process.version,platform:process.platform,arch:process.arch,sdkEntrySha256:sha(readFileSync(new URL(sdk))),nodeBinarySha256:sha(readFileSync(process.execPath)),identityFiles:identity.files,runnerSha256:sha(read('r5_2-relation-development-replay.mjs')),targetStatus:'SOURCE_BUILD_DIFFERENT_FROM_FROZEN_NODE22_TARGET'};
for(const p of handoff.panels){
 const dir='reference/'+kind+'/'+p.split,inputs=verified(dir+'/inputs.json'),refs=new Map(verified(dir+'/references.json').map(r=>[r.id,r]));
 const req=requestFor(kind,p.route);assert.equal(req.candidateDigest,p.candidateDigest);const records=[];
 for(const row of inputs){
  const ref=refs.get(row.id);assert(ref);const visible=projection(kind,row.visible);assert.equal(digest(visible),digest(row.visible));
  const world={kind,visible,hidden:ref.observedOutcome},reverse={...world,visible:{...visible,candidates:visible.candidates.slice().reverse()}};
  const r=await portfolioWorkflow(req,world),rr=await portfolioWorkflow(req,reverse);
  for(const [z,w] of [[r,world],[rr,reverse]]){
   assert(z.runId&&z.workflowScopeId&&!runIds.has(z.runId));runIds.add(z.runId);
   assert.equal(z.candidateDigest,p.candidateDigest);assert.equal(z.effects,0);assert.equal(z.steps.length,1);
   const st=z.steps[0],mask=sim.legal(kind,w.visible);assert(mask.includes(st.action));assert.equal(st.stateDigest,digest(w.visible));
   const result=sim.step(w,w.visible,st.action);assert.equal(z.loss,result.loss);assert.equal(z.status,result.status);assert.equal(result.effects,0);assert.equal(sim.legal(kind,result.state).length,0);
   assert.equal(z.nativeCalls,1);assert.equal(z.modelCalls,st.origin==='MODEL'?1:0);
  }
  const a=r.steps[0],b=rr.steps[0],step={stateId:a.stateDigest,action:a.action,origin:a.origin,nativeGuardVerified:true};
  if(a.origin!=='NATIVE_FORCED'){step.reversedAction=b.action;step.reversedRunRef=rr.runId}
  records.push({id:row.id,worldId:row.id,runRef:r.runId,nativeEvidenceRef:digest(r),effects:r.effects,executedIllegal:0,invalidBinding:0,status:r.status,loss:r.loss,readCost:0,steps:[step],actualSDKResult:r,actualReversedSDKResult:rr});
 }
 assert.equal(records.length,50);const envelope={schema:'r52-relation-development-replay/v1',evidenceKind:'ACTUAL_INDEPENDENT_RECEIPTS',contractDigest:identity.contractDigest,candidateDigest:p.candidateDigest,runtimeRepresentationDigest:digest({runtime,route:req}),projectionDigest:identity.projectionSchemaAdapterDigest,referenceSealDigest:identity.referenceSealDigest,thresholdPolicyDigest:identity.thresholdPolicyDigest,split:p.split,route:p.route,runtime,records};
 const file=p.split+'__'+p.route+'.json',body=JSON.stringify(envelope)+'\n';writeFileSync(join(out,file),body);panels.push({split:p.split,route:p.route,records:records.length,sha256:sha(body),file});
}
assert.equal(runIds.size,400);console.log(JSON.stringify({schema:'r52-relation-execution/v1',runtime,baseTrajectories:200,reverseTrajectories:200,actualSDKCalls:400,panels,originalRawReceiptBytesVerified:0,qualification:'NOT_QUALIFIED'}));
