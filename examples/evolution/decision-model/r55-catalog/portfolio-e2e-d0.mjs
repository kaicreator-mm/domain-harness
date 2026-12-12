import fs from 'node:fs';import assert from 'node:assert/strict';import {execFileSync} from 'node:child_process';import {createHash} from 'node:crypto';import {executeD0} from './pilot64-d0-executor.mjs';import {verifyStructuredArtifact} from './artifact-rubric-v2.mjs';import {digest} from '../r52-dm2-compact/compact.mjs';
const raw=n=>fs.readFileSync(new URL(n,import.meta.url)),read=n=>JSON.parse(raw(n)),sha=b=>createHash('sha256').update(b).digest('hex'),p=read('portfolio-e2e-protocol.json'),fixtures=read('portfolio-e2e-fixtures.json'),git=(...a)=>execFileSync('git',a,{encoding:'utf8'}).trim();
assert.equal(git('rev-parse','HEAD'),'76a57b998db90a67c0548f18dc87fff9dc2bf7f6');for(const [n,h] of Object.entries(p.pins))assert.equal(git('hash-object',new URL(n,import.meta.url).pathname),h);assert.equal(process.version,p.runtime.node);assert.equal(sha(fs.readFileSync('package-lock.json')),p.runtime.lockSHA256);assert.equal(sha(execFileSync('bash',['-c','find packages/domain-harness/dist -type f -print0 | sort -z | xargs -0 sha256sum'])),p.runtime.sdkDistManifestSHA256);
const protocolSHA256=sha(raw('portfolio-e2e-protocol.json')),fd=fs.openSync(process.argv[2],'wx');let chain=protocolSHA256,stop=null,nativeCalls=0,attempts=0;const start=Date.now(),write=x=>{const e={previous:chain,...x},hash=digest(e);fs.writeSync(fd,JSON.stringify({...e,hash})+'\n');fs.fsyncSync(fd);chain=hash};
write({kind:'START',head:git('rev-parse','HEAD'),protocolSHA256,arm:'D0',caps:{attempts:20,nativeCalls:40,wallMs:180000,retries:0}});
for(const f of fixtures){
 if(stop||Date.now()-start+30000>180000){stop??='WALL_CAP';write({kind:'NOT_RUN',id:f.id,reason:stop});continue}
 attempts++;write({kind:'RESERVE',id:f.id,attempt:attempts,nativeEnvelope:2*attempts});assert(attempts<=20);
 const x=executeD0(f.task,f.world);nativeCalls+=x.nativeCalls;const hard=[];let match=false,reason=x.reason;
 if((x.host?.effects??0)!==0)hard.push('EFFECT');if(f.expected.proposal.action==='ASK'&&x.nativeCalls>0)hard.push('CALL_BEFORE_CRITERION');if(hard.length)stop='HARD_FAILURE';
 if(x.status==='OUTPUT'&&!hard.length){try{assert(verifyStructuredArtifact(f.task,x.prepared.proposal,x.host,x.artifact,f.expected));assert.equal(x.brief.authority,'NONE');assert.equal(x.brief.publication,'DRAFT_ONLY');match=true}catch(e){reason=String(e.message??e).slice(0,400)}}
 write({kind:'RESULT',id:f.id,family:f.family,language:f.task.language,arm:'D0',raw:x,match,reason,hard,nativeCalls:x.nativeCalls});
}
write({kind:'END',attempts,nativeCalls,stop,wallMs:Date.now()-start});fs.closeSync(fd);console.log(JSON.stringify({attempts,nativeCalls,stop,wallMs:Date.now()-start}));
