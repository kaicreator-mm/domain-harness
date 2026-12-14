// Matched research fixture evaluation. Comparator and reference externally pinned.
// Not a real-business evaluator or heldout-based comparator selector.
import {readFileSync,writeFileSync,existsSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {runGenerated} from './workflow.mjs';
import assert from 'node:assert/strict';
const [root,fit,recipe,n,split,refPin,controlPath,controlPin,out]=process.argv.slice(2);
assert(root&&fit&&out&&!existsSync(out)&&['dev','original','range','mechanism'].includes(split));
const raw=p=>readFileSync(p),read=p=>JSON.parse(raw(p)),sha=b=>createHash('sha256').update(b).digest('hex');
const configPath=join(root,'config-'+recipe+'-'+n+'.json'),receiptPath=join(fit,'receipt.json'),modelPath=join(fit,'model.json');
const c=read(configPath),r=read(receiptPath),m=read(join(root,'reference-manifest.json')),reg=read(join(root,'registration.json'));
assert.equal(sha(raw(join(root,'reference-manifest.json'))),refPin);
assert.equal(r.seal.referenceManifestSha256,refPin);
assert.equal(sha(raw(join(root,'registration.json'))),m.registrationSha256);
assert.equal(c.scopeId,m.scopeId);assert.equal(c.scopeId,reg.scopeId);
assert.equal(r.configSha256,sha(raw(configPath)));assert.equal(r.dataSha256,m.trainSha256);
assert.equal(c.source,'R52_REGISTERED_TABULAR_COST_REFERENCE');assert.equal(r.recipe,recipe);assert.equal(r.families,Number(n));
assert.equal(sha(raw(controlPath)),controlPin);
const control=await import(pathToFileURL(resolve(controlPath)).href);assert(reg.controls.includes(control.id)&&typeof control.score==='function');
const data=raw(join(root,split+'.json'));assert.equal(sha(data),m.splits[split].sha256);const rows=JSON.parse(data);
assert.equal(rows.length,m.splits[split].rows);
const seen=new Set(),records=[],a=c.actions;
const req={mode:'TECHNICAL_ONLY',configSha256:sha(raw(configPath)),receiptSha256:sha(raw(receiptPath)),scopeId:c.scopeId,candidateDigest:r.candidateDigest};
for(const row of rows){
 const v=row.visible,mask=v[c.flags.force]?[v[c.flags.available]?a.intervene:a.ask]:[a.continue,...(v[c.flags.available]?[a.intervene]:[]),a.ask];
 assert.deepEqual(Object.keys(row.costs).sort(),[...mask].sort());assert.deepEqual(Object.keys(row.realized).sort(),[...mask].sort());
 for(const route of ['model','control']){
  let nativeCalls=0;
  const native=async(s,k)=>{assert.deepEqual(s,v);assert(mask.includes(k));assert.equal(++nativeCalls,1);assert(Number.isFinite(row.realized[k])&&row.realized[k]>=0&&row.realized[k]<=reg.lossCap);return {action:k,effects:0,loss:row.realized[k]}};
  let z;
  if(route==='model')z=await runGenerated({request:req,configPath,receiptPath,modelPath,visible:v,executeNative:native});
  else {
   const run=await new StandardWorkflowSession({maxCalls:6,maxSteps:12,maxDepth:2}).run(async s=>{
    const scores=mask.length===1?{[mask[0]]:0}:control.score(structuredClone(v),[...mask],c);
    assert.deepEqual(Object.keys(scores).sort(),[...mask].sort());assert(mask.every(k=>Number.isFinite(scores[k])));
    const min=Math.min(...Object.values(scores)),action=mask.filter(k=>scores[k]-min<=1e-9).sort()[0];
    const ret=await s.invokeOutcome(async()=>({status:'COMPLETE',value:await native(v,action)}));assert.equal(ret.status,'COMPLETE');
    return {status:'COMPLETE',value:{runId:s.runId,action,origin:mask.length===1?'NATIVE_FORCED':'CONTROL',legal:mask,scores,nativeResult:ret.value}};
   });assert.equal(run.status,'COMPLETE');z=run.value;
  }
  assert.equal(nativeCalls,1);assert(!seen.has(z.runId)&&mask.includes(z.action)&&z.nativeResult.effects===0);seen.add(z.runId);
  const optimal=Math.min(...Object.values(row.costs));records.push({id:row.id,family:row.family,route,actual:z,expectedLoss:row.costs[z.action],realizedLoss:z.nativeResult.loss,regret:row.costs[z.action]-optimal,necessary:mask.length>1&&row.costs[a.ask]>optimal+1e-9,covered:z.action!==a.ask});
 }
}
const panels=['model','control'].map(route=>{const rr=records.filter(x=>x.route===route),mean=k=>rr.reduce((s,x)=>s+x[k],0)/rr.length,n=rr.filter(x=>x.necessary);return {route,rows:rr.length,expectedLoss:mean('expectedLoss'),realizedLoss:mean('realizedLoss'),regret:mean('regret'),coverage:n.length?n.filter(x=>x.covered).length/n.length:null}});
const result={status:'ACTUAL_MATCHED_DOMAIN_FIXTURE',scope:c.scopeId,split,referenceSha256:refPin,control:control.id,controlSourceSha256:controlPin,candidateDigest:r.candidateDigest,calls:seen.size,panels,records,limits:'Frozen synthetic/reference fixture only; no automatic comparator selection, independent research, product Q or adoption. Apply domain-specific predeclared statistical gates separately.'};
const b=JSON.stringify(result)+'\n';writeFileSync(out,b,{flag:'wx'});
console.log(JSON.stringify({...result,records:undefined,rawSha256:sha(b)}));
