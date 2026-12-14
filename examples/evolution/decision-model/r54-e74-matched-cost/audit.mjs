// E74: historical comparison accounting only, no execution or regrading.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {digest,bind} from '../r52-dm2-compact/compact.mjs';
const hash=x=>createHash('sha256').update(x).digest('hex');
const dir=new URL('../r53-modern-dm2/',import.meta.url),bytes=f=>fs.readFileSync(new URL(f,dir)),read=f=>JSON.parse(bytes(f));
const inputs=read('m153-dev-inputs.json'),d0=read('m153-d0-actual-rows.json'),d1d2=read('m158-mc03-actual-rows.json'),review0=read('m153-d0-review.json'),review=read('m158-mc03-semantic-review.json'),receipt=read('m158-mc03-mc03-run-receipt.json');
assert.equal(hash(bytes('m153-dev-inputs.json')),receipt.evaluation.inputSha256);
assert.equal(hash(bytes('m153-d0-actual-rows.json')),review0.actualRowsSha256);
assert.equal(hash(bytes('m158-mc03-actual-rows.json')),review.actualRowsSha256);
assert.equal(review.actualRowsSha256,receipt.evaluation.rowsSha256);
assert.equal(inputs.length,8);assert.equal(d0.length,8);assert.equal(d1d2.length,16);
const byId=new Map(inputs.map(x=>[x.id,x]));assert.equal(byId.size,8);
const seenRuns=new Set(),replies=new Map(),seenRows=new Set(),seenReviews=new Set();
const zero={rows:0,fullPass:0,proposalExact:0,factsExact:0,nativeCalls:0,modelCalls:0,proposalCalls:0,adviceCalls:0,promptTokens:0,completionTokens:0,cachedPromptTokens:0,requestSeconds:0,adviceLengthStops:0,statusCounts:{}};
const stats=Object.fromEntries(['D0','D1','D2'].map(k=>[k,structuredClone(zero)]));
const pair=[];
function checkHost(x,r,p,h){
 assert.equal(h.effects,0);const calls=bind(x.task,p);assert.equal(h.calls,calls.length);assert.equal(h.receipts.length,calls.length);
 return h.receipts.map((v,i)=>{assert(!seenRuns.has(v.runId),'RUN_REUSE');seenRuns.add(v.runId);assert.equal(v.requestId,calls[i].requestId);assert.equal(v.requestDigest,digest(calls[i].args));assert.equal(v.resultDigest,digest(v.result));return [v.requestId,v.requestDigest,v.resultDigest]});
}
function addReply(r,kind,s){
 const z=r[kind+'Reply'];if(!z)return 0;
 const v=z.response,u=v.usage;
 assert(v.id&&Number.isFinite(z.seconds)&&z.seconds>=0);
 for(const k of ['prompt_tokens','completion_tokens','total_tokens'])assert(Number.isSafeInteger(u[k])&&u[k]>=0);
 assert.equal(u.total_tokens,u.prompt_tokens+u.completion_tokens);
 const cached=u.prompt_tokens_details?.cached_tokens??0;assert(Number.isSafeInteger(cached)&&cached>=0&&cached<=u.prompt_tokens);
 const ident=digest(z),old=replies.get(v.id);
 if(old){assert.equal(kind,'proposal');assert.equal(old.ident,ident);assert.equal(old.route,r.route);assert.equal(old.family,r.family);return 0}
 replies.set(v.id,{ident,route:r.route,family:r.family,kind});
 s.modelCalls++;s[kind+'Calls']++;s.promptTokens+=u.prompt_tokens;s.completionTokens+=u.completion_tokens;s.cachedPromptTokens+=cached;s.requestSeconds+=z.seconds;
 if(kind==='advice'&&v.choices[0].finish_reason==='length')s.adviceLengthStops++;
 return 1;
}
for(const x of inputs){
 const n=d0.find(r=>r.id===x.id),nr=review0.rows.find(r=>r.id===x.id);assert(n&&nr&&n.family===x.family);
 assert.equal(d0.filter(r=>r.id===x.id).length,1);assert.equal(review0.rows.filter(r=>r.id===x.id).length,1);
 const nh=checkHost(x,n,n.proposal,n.host),s0=stats.D0;
 s0.rows++;s0.nativeCalls+=nh.length;s0.fullPass+=Number(nr.fullRequestedArtifactPass);s0.proposalExact+=Number(nr.typedProposalExact);s0.factsExact+=Number(nr.actualFactsExact);
 const p={id:x.id,family:x.family,D0:{fullPass:nr.fullRequestedArtifactPass,proposalExact:nr.typedProposalExact,factsExact:nr.actualFactsExact,nativeCalls:nh.length}};
 for(const route of ['D1','D2']){
  const r=d1d2.find(r=>r.id===x.id&&r.route===route),v=review.rows.find(r=>r.id===x.id&&r.route===route);assert(r&&v&&r.family===x.family&&r.status===v.status);
  const key=route+'|'+x.id;assert(!seenRows.has(key));seenRows.add(key);assert.equal(review.rows.filter(z=>z.id===x.id&&z.route===route).length,1);seenReviews.add(key);
  const s=stats[route];s.rows++;s.fullPass+=Number(v.fullArtifactPass);s.proposalExact+=Number(v.proposalExact);s.factsExact+=Number(v.factsExact);assert.equal(r.effects,0);
  const h=r.execution;let match=null;
  if(h){const mh=checkHost(x,r,r.proposal,h);assert.equal(r.actualNativeCalls,mh.length);match=digest(mh)===digest(nh);if(v.factsExact)assert(match,'FACT_RECEIPT_MISMATCH');}
  else assert.equal(r.actualNativeCalls,0);
  s.nativeCalls+=r.actualNativeCalls;
  const unique=addReply(r,'proposal',s)+addReply(r,'advice',s);assert.equal(unique,r.modelCalls,'CALL_ACCOUNTING');
  s.statusCounts[r.status]=(s.statusCounts[r.status]??0)+1;
  p[route]={fullPass:v.fullArtifactPass,proposalExact:v.proposalExact,factsExact:v.factsExact,matchedReceiptDigests:match,uniqueModelCalls:unique,status:r.status,nativeCalls:r.actualNativeCalls};
 }
 pair.push(p);
}
assert.equal(seenRows.size,16);assert.equal(seenReviews.size,16);assert.equal(replies.size,receipt.evaluation.modelCalls);assert.equal(stats.D1.nativeCalls+stats.D2.nativeCalls,receipt.evaluation.actualNativeCalls);
assert.equal(stats.D0.nativeCalls,review0.metrics.actualNativeCalls);assert.equal(stats.D0.fullPass,review0.metrics.fullRequestedArtifactPass);
for(const route of ['D1','D2']){const s=stats[route],v=review.metrics[route];for(const [k,q] of [['rows','rows'],['fullPass','fullArtifactPass'],['proposalExact','proposalExact'],['factsExact','factsExact']])assert.equal(s[k],v[q]);assert.equal(digest(s.statusCounts),digest(v.statusCounts))}
const result={status:'PASS_SCOPED_HISTORICAL_MATCHED_ACCOUNTING',scope:'M153/M158 synthetic contextual development only',stats,pair,uniqueNativeRuns:seenRuns.size,uniqueModelCalls:replies.size,sharedProposalRowOccurrences:d1d2.filter(r=>r.proposalReply).length,uniqueProposalCalls:stats.D1.proposalCalls+stats.D2.proposalCalls,combinedLeaseSeconds:receipt.gpuWallSeconds,combinedPeakMiB:receipt.peakMiB,fullQuality:'NOT_QUALIFIED',newSDKCalls:0,newModelCalls:0,newGPUAttempts:0,heldout:'NOT_READ'};
console.log('RESULT '+JSON.stringify(result));
