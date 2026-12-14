// Existing Catalog execution, actual model proposal only. No fallback or reference.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {bind,digest} from '../r52-dm2-compact/compact.mjs';
import {nativeFacts} from '../r52-dm2-compact/research_routes.mjs';
const {task,typed,proposal,world}=JSON.parse(readFileSync(0,'utf8'));
const reject=reason=>console.log(JSON.stringify({status:'REJECT_PROPOSAL',reason,calls:0,effects:0,receipts:[]}));
let calls;
try {
 assert(typed.focus==='feasibility');
 assert.deepEqual(typed.requestIds,task.requests.map(x=>x.id));
 calls=bind(task,proposal);
 assert(proposal.action==='PROPOSE'&&proposal.focus===typed.focus,'FOCUS_OR_ACTION');
 assert.deepEqual([...proposal.requestIds].sort(),[...typed.requestIds].sort(),'REQUIRED_REQUEST_SET');
} catch(e){reject(e.message);process.exit(0)}
const c=spawnSync(process.execPath,['--experimental-transform-types',new URL('../r52-dm2-compact/compact-host.mjs',import.meta.url).pathname],{input:JSON.stringify({task,proposal,world}),encoding:'utf8',timeout:30000});
assert.equal(c.status,0,c.stderr);
const h=JSON.parse(c.stdout);
assert.equal(h.status,'OBSERVED');assert.equal(h.effects,0);assert.equal(h.calls,calls.length);
const ids=new Set();
for(const [i,r] of h.receipts.entries()){
 assert.equal(r.requestId,calls[i].requestId);assert.equal(r.requestDigest,digest(calls[i].args));
 assert.equal(r.resultDigest,digest(r.result));assert(r.runId&&r.scopeId&&!ids.has(r.runId));ids.add(r.runId);
 assert(r.result.status!=='REJECT'||!Object.hasOwn(r.result,'value'));
}
console.log(JSON.stringify({...h,nativeFacts:nativeFacts(h.post)}));
