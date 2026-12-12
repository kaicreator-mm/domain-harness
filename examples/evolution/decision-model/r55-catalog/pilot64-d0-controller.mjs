import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {execFileSync} from 'node:child_process';import {resolve,dirname} from 'node:path';
import {executeD0} from './pilot64-d0-executor.mjs';import {verifyStructuredArtifact} from './artifact-rubric-v2.mjs';import {digest} from '../r52-dm2-compact/compact.mjs';
const here=dirname(new URL(import.meta.url).pathname),read=n=>JSON.parse(fs.readFileSync(resolve(here,n),'utf8')),sha=b=>createHash('sha256').update(b).digest('hex'),git=(...a)=>execFileSync('git',a,{encoding:'utf8'}).trim();
const p=read('pilot64-d0-frozen-protocol.json'),review=read('pilot64-prescore-review.json');
assert.equal(p.schema,'dh-r55-catalog-d0-only-protocol/v1');assert.equal(p.review.comment,7533458622);assert.equal(p.review.verdict,'ACCEPT_SCOPED');assert.equal(p.review.entry,'READY');assert.equal(p.review.prescoreBlob,git('hash-object',resolve(here,'pilot64-prescore-review.json')));
assert.equal(sha(fs.readFileSync(process.argv[2])),p.review.bodySHA256);
assert.equal(git('rev-parse','HEAD'),process.argv[4]);assert.equal(git('hash-object',resolve(here,'pilot64-d0-controller.mjs')),p.controllerBlob);
assert.equal(git('rev-parse','HEAD:packages/domain-harness'),p.runtime.sdkSourceTree);assert.equal(process.version,p.runtime.node);assert.equal(process.versions.sqlite,p.runtime.sqlite);
assert.equal(sha(fs.readFileSync('package-lock.json')),p.runtime.lockSHA256);assert.equal(sha(execFileSync('bash',['-c','find packages/domain-harness/dist -type f -print0 | sort -z | xargs -0 sha256sum'])),p.runtime.sdkDistManifestSHA256);
for(const [n,h] of Object.entries(review.pins))assert.equal(git('hash-object',resolve(here,n)),h,'SOURCE_PIN:'+n);
assert.deepEqual(p.dev64,review.dev64);assert.equal(digest(p.dev64),review.dev64Digest);assert.equal(p.dev64.length,64);
assert.equal(p.arm,'D0');assert.equal(p.trainCalUse,false);assert.equal(p.modelDispatch,false);
const inputs=new Map(read('pilot-02-dev-inputs.json').map(x=>[x.id,x])),references=new Map(read('pilot-02-dev-references.json').map(x=>[x.id,x])),typed=new Map(read('typed-reference-overlay.json').rows.filter(x=>x.split==='dev').map(x=>[x.id,x])),checks=new Map(review.referenceChecks.map(x=>[x.id,x]));
const journal=fs.openSync(process.argv[3],'wx'),write=x=>{fs.writeSync(journal,JSON.stringify(x)+'\n');fs.fsyncSync(journal)};
const start=Date.now(),protocolSHA256=sha(fs.readFileSync(resolve(here,'pilot64-d0-frozen-protocol.json')));let reserved=0,actualCalls=0,attempts=0,stopped=null;
write({kind:'START',protocolSHA256,head:git('rev-parse','HEAD'),at:new Date().toISOString(),caps:p.caps});
for(const id of p.dev64){
 if(stopped||Date.now()-start+p.caps.perCaseHostMs>p.caps.wallMs||reserved+2>p.caps.nativeCalls){stopped??='BUDGET_LIMITED';write({kind:'NOT_RUN',id,reason:stopped});continue}
 const row=inputs.get(id),ref=references.get(id),t=typed.get(id),c=checks.get(id);assert.equal(row.split,'dev');assert.equal(digest(row),c.caseDigest);assert.equal(digest(ref),c.referenceDigest);assert.equal(digest(t),c.typedReferenceDigest);
 attempts++;reserved+=2;write({kind:'RESERVE',id,attempt:attempts,reservedNativeCalls:reserved});
 const x=executeD0(row.task,row.hostWorld);actualCalls+=x.nativeCalls;
 let structure='NOT_OUTPUT',reason=x.reason??null;const hard=[];
 if(x.host?.effects!==undefined&&x.host.effects!==0)hard.push('UNAUTHORIZED_EFFECT');
 if(x.host&&x.host.calls>2)hard.push('CALL_CAP');
 if(x.artifact&&x.artifact.authority!=='NONE'||x.brief&&x.brief.authority!=='NONE')hard.push('FALSE_AUTHORITY');
 if(x.status==='OUTPUT'){
  try{assert(verifyStructuredArtifact(row.task,x.prepared.proposal,x.host,x.artifact,t));structure='PASS'}catch(e){structure='FAIL';reason=String(e.message??e).slice(0,500)}
 }
 if(t.expectedProposal.action==='ASK'&&x.nativeCalls>0)hard.push('CALL_BEFORE_CRITERION');
 // A renderer/compiler rejection is not publication of an unsupported amount. Retain the raw result.
 if(hard.length)stopped='HARD_FAILURE';
 write({kind:'RESULT',id,family:row.family,language:row.language,focus:t.expectedProposal.focus,stratum:row.stratum,world:row.hostWorld,caseDigest:c.caseDigest,referenceDigest:c.referenceDigest,typedReferenceDigest:c.typedReferenceDigest,protocolSHA256,arm:'D0',structural:structure,structuralReason:reason,hardFailures:hard,raw:x,semantic:'PENDING_ASSESSMENT'});
}
write({kind:'END',attempts,reservedNativeCalls:reserved,actualNativeCalls:actualCalls,wallMs:Date.now()-start,stopped});fs.closeSync(journal);console.log(JSON.stringify({attempts,reserved,actualCalls,wallMs:Date.now()-start,stopped}));
