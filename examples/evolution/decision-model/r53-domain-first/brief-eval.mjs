import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {brief} from './brief-native.mjs';
import {digest} from '../r52-dm2-compact/compact.mjs';
const dir=new URL('./',import.meta.url);
const read=n=>readFileSync(new URL(n,dir));
const sha=b=>createHash('sha256').update(b).digest('hex');
const policy=JSON.parse(read('brief-policy.json'));
const raw=read('brief-inputs.json');assert.equal(sha(raw),policy.files['brief-inputs.json']);
const rows=JSON.parse(raw).filter(x=>x.split==='dev');assert.equal(rows.length,20);
const actual=[],seen=new Set();
for(const x of rows){
 const task={language:'en',question:'Structured procurement decision brief.',requests:['A','B'].map((id,i)=>({id,request:{isbn:['9780306406157','9780131103627'][i],revision:'isbn13-2026-11-24',quantity:x.quantities[i],budgetCents:x.budgets[i]}})),confirmed:true,current:true,readOnly:true,limits:{maxDistinctTools:2,maxModelTurns:3}};
 const proposal={action:'PROPOSE',focus:'feasibility',requestIds:['A','B']}; // explicit fixed eligible reads, not a learned decision
 const tick=performance.now();
 const p=spawnSync(process.execPath,['--experimental-transform-types',new URL('../r52-dm2-compact/compact-host.mjs',dir).pathname],{input:JSON.stringify({task,proposal,world:x.world}),encoding:'utf8',timeout:30000});
 assert.equal(p.status,0,p.stderr);const host=JSON.parse(p.stdout);
 assert.equal(host.calls,2);assert.equal(host.effects,0);
 for(const r of host.receipts){assert.equal(digest(r.result),r.resultDigest);assert(!seen.has(r.runId));seen.add(r.runId);}
 const artifact=brief(x,host);
 for(const r of host.receipts){assert.equal(artifact.links[r.requestId].resultDigest,r.resultDigest);}
 actual.push({id:x.id,input:x,host,artifact,milliseconds:performance.now()-tick});
}
const before=JSON.stringify(actual,null,2)+'\n';writeFileSync(process.argv[2]+'/pre-score.json',before);
// Only after actual results are captured load the expected output.
const rr=read('brief-references.json');assert.equal(sha(rr),policy.files['brief-references.json']);const refs=new Map(JSON.parse(rr).map(x=>[x.id,x]));
const scored=actual.map(x=>{const {links,...v}=x.artifact;const {id,...expected}=refs.get(x.id);return {...x,pass:digest(v)===digest(expected)}});
const nextCounts={};for(const x of scored)nextCounts[x.artifact.next]=(nextCounts[x.artifact.next]??0)+1;
const statusCounts={};for(const x of scored)for(const a of x.artifact.alternatives)statusCounts[a.reason]=(statusCounts[a.reason]??0)+1;
const bytes=JSON.stringify(scored,null,2)+'\n';writeFileSync(process.argv[2]+'/actual-rows.json',bytes);
const report={schema:'dh-r53-m142-brief-d0-execution/v1',status:'ACTUAL_D0_COMPLETE',node:process.version,policySha256:sha(read('brief-policy.json')),preScoreSha256:sha(before),rowsSha256:sha(bytes),cases:scored.length,passes:scored.filter(x=>x.pass).length,nativeCalls:seen.size,modelCalls:0,effects:0,nextCounts,statusCounts,medianMs:scored.map(x=>x.milliseconds).sort((a,b)=>a-b)[10],heldout:'NOT_READ',source:JSON.parse(readFileSync(process.argv[2]+'/source-pins.json','utf8')),limits:['Synthetic explicit structured criteria, bounded Catalog fixture; no claim of general residual or live user coverage.','Actual native SDK/SQLite receipts; original model proposal/tool witness unaffected.','No claim of independent or product qualification.']};
writeFileSync(process.argv[2]+'/receipt.json',JSON.stringify(report,null,2)+'\n');console.log(JSON.stringify(report));
