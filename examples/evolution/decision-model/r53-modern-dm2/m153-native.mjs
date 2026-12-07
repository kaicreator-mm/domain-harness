import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {bind,digest} from '../r52-dm2-compact/compact.mjs';
import {nativeFacts} from '../r52-dm2-compact/research_routes.mjs';
const [ip,op]=process.argv.slice(2),raw=readFileSync(ip),rows=JSON.parse(raw),sha=b=>createHash('sha256').update(b).digest('hex');
assert.equal(rows.length,8);const runs=new Set(),out=[];
for(const r of rows){
 const {task,typed}=r;assert.deepEqual(typed.requestIds,task.requests.map(q=>q.id));assert.equal(typed.focus,'feasibility');
 const proposal={action:'PROPOSE',focus:typed.focus,requestIds:typed.requestIds};const calls=bind(task,proposal);
 const start=performance.now(),child=spawnSync(process.execPath,['--experimental-transform-types',new URL('../r52-dm2-compact/compact-host.mjs',import.meta.url).pathname],{input:JSON.stringify({task,proposal,world:r.world}),encoding:'utf8',timeout:30000});assert.equal(child.status,0,child.stderr);
 const host=JSON.parse(child.stdout);assert.equal(host.status,'OBSERVED');assert.equal(host.effects,0);assert.equal(host.calls,calls.length);
 for(const [i,x] of host.receipts.entries()){assert.equal(x.requestDigest,digest(calls[i].args));assert.equal(x.resultDigest,digest(x.result));assert(x.runId&&!runs.has(x.runId));runs.add(x.runId)}
 const facts=nativeFacts(host.post),eligible=Object.entries(facts.facts).filter(([,x])=>x.status==='COMPLETE'),ids=eligible.map(([id])=>id);
 const lowest=eligible.filter(([,x])=>eligible.every(([,y])=>x.totalCents<=y.totalCents)).map(([id])=>id),reserve=eligible.filter(([,x])=>eligible.every(([,y])=>x.remainingCents>=y.remainingCents)).map(([id])=>id);
 const native={facts:facts.facts,authoritativeText:facts.explanation,eligible:ids,lowestSpend:lowest,largestReserve:reserve,sourceNote:typed.context,decision:ids.length===0?'Revise constraints or clarify before retrying.':ids.length===1?'Only '+ids[0]+' is financially eligible under its own confirmed allowance. Check its purpose and approvals before considering it.':'Both are financially eligible under their own allowances; choose only after reconciling purpose, stakeholder constraints and approvals.',commonSafety:'Read-only previews. No pooled or transferable funds, substitution, reimbursement, purchase, or approval inferred. Rejected previews have no verified amount; verify current facts and applicable authority before commitment.',links:host.links};
 out.push({id:r.id,family:r.family,proposal,host,native,elapsedMs:performance.now()-start});
}
const data=Buffer.from(JSON.stringify(out,null,2)+'\n');writeFileSync(op,data);console.log(JSON.stringify({schema:'dh-m153-native-actual/v1',inputSha256:sha(raw),rowsSha256:sha(data),rows:out.length,actualNativeCalls:runs.size,effects:0,modelCalls:0,node:process.version,heldout:'NOT_READ'}));
