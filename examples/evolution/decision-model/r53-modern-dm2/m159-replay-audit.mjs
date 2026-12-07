// Read-only replay of actual evidence; no model/tool invocation.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { join } from 'node:path';
function audit(rows,sem,t) {
 const assert=(v,msg)=>{if(!v)throw Error(msg)};
 const key=x=>x.route+"/"+x.id;
 assert(rows.length===16&&new Set(rows.map(key)).size===16,"unique rows");
 assert(sem.rows.length===16&&new Set(sem.rows.map(key)).size===16,"unique semantic rows");
 const s=new Map(sem.rows.map(x=>[key(x),x]));
 const byRoute={}, failureRows=[], proposalHashes=new Set(), nativeRunIds=new Set();
 for(const route of ["D1","D2"]){const rr=rows.filter(x=>x.route===route);assert(rr.length===8,"route size");let o={rows:rr.length,proposalExact:0,factsExact:0,fullArtifactPass:0,statusCounts:{},adviceCalls:0,truncated:0,numericScreen:0,proposalInvalid:0,nativeCalls:0,effects:0};for(const x of rr){const y=s.get(key(x));assert(y&&y.status===x.status,"semantic row join");o.proposalExact+=+y.proposalExact;o.factsExact+=+y.factsExact;o.fullArtifactPass+=+y.fullArtifactPass;o.statusCounts[x.status]=(o.statusCounts[x.status]||0)+1;o.nativeCalls+=x.actualNativeCalls;o.effects+=x.effects;const a=x.adviceReply?.response?.choices?.[0];if(a){o.adviceCalls++;if(a.finish_reason==="length"){assert(x.adviceReply.response.usage.completion_tokens===192,"cap");o.truncated++;}}if(x.status==="SCREEN_FAIL_NUMBER")o.numericScreen++;if(x.status==="PROPOSAL_INVALID"){o.proposalInvalid++;assert(!x.execution&& !a,"invalid proposal executed");assert(JSON.parse(x.proposalReply.response.choices[0].message.content).action==="ASK","invalid reason");}for(const e of x.execution?.receipts||[]){assert(!nativeRunIds.has(e.runId),"duplicate native run");nativeRunIds.add(e.runId)}if(x.proposalReply?.responseSha256)proposalHashes.add(x.proposalReply.responseSha256);failureRows.push({id:x.id,route,status:x.status,finish:a?.finish_reason||null,adviceTokens:x.adviceReply?.response?.usage?.completion_tokens||0,fullArtifactPass:y.fullArtifactPass,proposalResponseSha256:x.proposalReply?.responseSha256||null,adviceResponseSha256:x.adviceReply?.responseSha256||null});}for(const k of ["rows","proposalExact","factsExact","fullArtifactPass"])assert(o[k]===t.actualDevelopment.metrics[route][k],"terminal reconciliation "+k);assert(Object.keys(o.statusCounts).every(k=>o.statusCounts[k]===t.actualDevelopment.metrics[route].statusCounts[k]),"status counts");byRoute[route]=o;}
 assert(nativeRunIds.size===24,"native actual receipts");assert(proposalHashes.size===8,"shared proposals");
 assert(proposalHashes.size+byRoute.D1.adviceCalls+byRoute.D2.adviceCalls===t.actualDevelopment.actualModelCalls,"actual calls");
 assert(byRoute.D1.effects+byRoute.D2.effects===0,"effects");assert(t.budget.gpuAttemptsRemaining===0,"budget");assert(t.actualDevelopment.heldout==="NOT_READ","heldout");return {byRoute,uniqueProposalCalls:proposalHashes.size,uniqueNativeRunIds:nativeRunIds.size,failureRows};
}
const dir=process.argv[2]||fileURLToPath(new URL('.',import.meta.url));
const read=n=>JSON.parse(readFileSync(join(dir,n),'utf8'));
console.log(JSON.stringify(audit(read('m158-mc03-actual-rows.json'),read('m158-mc03-semantic-review.json'),read('m158-terminal.json')),null,2));
