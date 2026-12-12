// D0 executor for the existing read-only Catalog Workflow. No model or scoring authority.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {prepare,finish} from './strong-d0.mjs';
import {renderBrief} from './business-brief.mjs';
import {digest} from '../r52-dm2-compact/compact.mjs';
export function executeD0(task,world){
 const start=Date.now(),taskDigest=digest(task);
 let prepared=null,host=null,artifact=null,brief=null,attemptedHost=false;
 const receipt=(status,reason=null)=>({status,reason,taskDigest,prepared,host,artifact,brief,attemptedHost,nativeCalls:host?.calls??0,elapsedMs:Date.now()-start,authority:'NONE',modelCalls:0});
 try{
  prepared=prepare(task);
  if(prepared.kind==='ABSTAIN')return receipt('ABSTAIN',prepared.reason);
  assert.equal(prepared.kind,'READY');assert(prepared.plan.calls.length<=2);
  attemptedHost=true;
  const proc=spawnSync(process.execPath,['--import','tsx',new URL('../r52-dm2-compact/compact-host.mjs',import.meta.url).pathname],{input:JSON.stringify({task,proposal:prepared.proposal,world}),encoding:'utf8',timeout:30000,maxBuffer:2*1024*1024});
  assert.equal(proc.status,0,proc.error?.message??proc.stderr);host=JSON.parse(proc.stdout);
  assert.equal(host.effects,0);artifact=finish(task,prepared,host);
  brief=renderBrief(task,prepared.proposal,host,artifact);
  assert.equal(digest(task),taskDigest);assert.equal(brief.authority,'NONE');assert.equal(brief.publication,'DRAFT_ONLY');
  return receipt('OUTPUT');
 }catch(e){return receipt('REJECT',String(e.message??e).slice(0,300))}
}
