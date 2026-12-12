// Replay the exact old generated candidate through the common transfer consumer
// on M102's already evaluated frozen original-conditional-law reference.
// No new fit, no fresh independent test claim, no product qualification.
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
import {runGenerated} from '../r5_1-generation-core/workflow.mjs';
const [root,out]=process.argv.slice(2);assert(root&&out);
const raw=p=>readFileSync(join(root,p)),read=p=>JSON.parse(raw(p)),sha=b=>createHash('sha256').update(b).digest('hex');
const check=(p,h)=>assert.equal(sha(raw(p)),h,p);
check('p07/original-law-manifest.json','8b4e719b046ecec25d75621a95a34041ebb8e7ba4d9f691b1dee24c6466cd1bc');
check('p07/original-law-receipts.json','4a6f5ce89f9fa76f640e284bbf72a66d5ab7de344fdeb6f69853cc9c6208ed84');
check('p07/original-law-summary.json','d5b25774bf0ebcdea2872da210ab6b62a6897a92cd11603f202b8315f40b7de7');
check('transfer/old/config-48.json','03b44fa4960005c6f2d8891d2abd42a56136cf0dd292fa248c7575c82a74828e');
check('transfer/old-fit/model.json','85c65632aedfc80b5992aa0637c0b628bf1b03f112b0d36d4f5565241e8b699c');
check('transfer/old-fit/receipt.json','d4d353ff26a542d76969299339f28ab4b0c672324468930c78876f1fb4fc51a0');
check('transfer/summary.json','fea419061a0572ccbcf4d1cccc360a6bfccfbe7cc3774fabc08bbb06f9a4b1fd');
const m=read('p07/original-law-manifest.json');check('p07/original-law-retention.json',m.rowsSha256);
const source=read('transfer/summary.json'),r=read('transfer/old-fit/receipt.json'),refs=read('p07/original-law-retention.json'),prior=read('p07/original-law-receipts.json');
assert.deepEqual(r,source.fitReceipts[0]);assert(source.fitReceipts.every(x=>JSON.stringify(x.commonIdentity)===JSON.stringify(r.commonIdentity)));
assert.equal(r.consumedDigest,'6c65a70ee2d6a9b0299d3401ac305bf0d57e97fb4c26524914e2c6e444aaa9e3');
assert.equal(r.rows,224);assert.equal(refs.length,80);assert.equal(new Set(refs.map(z=>z.family)).size,16);
const old=new Map(prior.filter(z=>z.route==='unchanged').map(z=>[z.id,z])),ctrl=new Map(prior.filter(z=>z.route==='interaction-logistic').map(z=>[z.id,z]));
assert.equal(old.size,80);assert.equal(ctrl.size,80);
const used=new Set(prior.map(z=>z.runId)),records=[];
const req={mode:'TECHNICAL_ONLY',scopeId:r.scopeId,configSha256:r.configSha256,receiptSha256:sha(raw('transfer/old-fit/receipt.json')),candidateDigest:r.candidateDigest};
for(const row of refs){
 const a=old.get(row.id),b=ctrl.get(row.id);assert(a&&b&&a.family===row.family&&b.family===row.family&&a.candidateDigest===r.candidateDigest);
 let calls=0;const z=await runGenerated({request:req,configPath:join(root,'transfer/old/config-48.json'),receiptPath:join(root,'transfer/old-fit/receipt.json'),modelPath:join(root,'transfer/old-fit/model.json'),visible:row.visible,executeNative:async(v,k)=>{assert.deepEqual(v,row.visible);assert(a.legal.includes(k));assert.equal(++calls,1);return {action:k,effects:0,loss:k==='MONITOR'?(row.failure?8:0):k==='INSPECT'?2:3}}});
 assert.equal(calls,1);assert(z.runId&&z.workflowScopeId&&!used.has(z.runId));used.add(z.runId);
 assert.equal(z.action,a.action);assert.equal(z.origin,a.origin);assert.deepEqual(z.legal,a.legal);assert.deepEqual(z.nativeResult,a.nativeResult);assert.equal(z.qualification,'NOT_QUALIFIED');
 const cost={MONITOR:8*row.probability,INSPECT:2,ASK:3};assert.equal(cost[z.action],a.expectedLoss);assert.equal(cost[b.action],b.expectedLoss);
 const optimal=Math.min(...z.legal.map(k=>cost[k]));
 assert.equal(cost[z.action]-optimal,a.regret);
 records.push({id:row.id,family:row.family,actual:z,priorRunId:a.runId,controlRunId:b.runId,controlAction:b.action,expectedLoss:a.expectedLoss,controlExpectedLoss:b.expectedLoss,realizedLoss:a.realizedLoss,controlRealizedLoss:b.realizedLoss,regret:a.regret,necessary:a.necessary,covered:a.covered});
}
assert.equal(records.length,80);const mean=k=>records.reduce((s,z)=>s+z[k],0)/records.length;
const result={status:'ACTUAL_COMMON_CORE_EXACT_LAW_SEMANTIC_BRIDGE',sourceHead:'70442adc31a1690ae326424e263b05ace03ac069',node:process.version,scopeId:r.scopeId,candidateDigest:r.candidateDigest,commonIdentity:r.commonIdentity,trainingReceiptSha256:req.receiptSha256,configSha256:r.configSha256,referenceManifestSha256:sha(raw('p07/original-law-manifest.json')),priorRecordsSha256:sha(raw('p07/original-law-receipts.json')),historicalTransferSummarySha256:sha(raw('transfer/summary.json')),actualNewSDKCalls:80,semanticParity:80,reusedControlCalls:80,reusedPriorModelCalls:80,newFits:0,expectedLoss:mean('expectedLoss'),controlExpectedLoss:mean('controlExpectedLoss'),realizedLoss:mean('realizedLoss'),controlRealizedLoss:mean('controlRealizedLoss'),necessary:records.filter(z=>z.necessary).length,coverage:records.filter(z=>z.necessary&&z.covered).length/records.filter(z=>z.necessary).length,records,limits:'Same original frozen fit receipts and exact common consumer; M102 reference previously evaluated, retrospective integration bridge only. Fresh family sampler exact conditional law, not private distribution. Queue evidence reused, no new domain, no new blind test or product Q.'};
const body=JSON.stringify(result)+'\n';writeFileSync(out,body,{flag:'wx'});console.log(JSON.stringify({...result,records:undefined,rawSha256:sha(body)}));
