import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {gunzipSync} from 'node:zlib';
import {digest} from '../r52-dm2-compact/compact.mjs';import {verifyStructuredArtifact} from './artifact-rubric-v2.mjs';import {renderBrief} from './business-brief.mjs';
const raw=n=>fs.readFileSync(new URL(n,import.meta.url)),read=n=>JSON.parse(raw(n)),sha=b=>createHash('sha256').update(b).digest('hex'),p=read('portfolio-e2e-protocol.json'),fixtures=read('portfolio-e2e-fixtures.json'),protocolSHA256=sha(raw('portfolio-e2e-protocol.json')),eq=(a,b)=>digest(a)===digest(b);
const rows=[];
for(const modelId of ['D0',...p.models.map(x=>x.id)]){
 const prefix='portfolio-e2e-results/'+modelId+'/portfolio-e2e-',j=raw(prefix+'actual.jsonl'),events=j.toString().trim().split('\n').map(JSON.parse),start=events[0],end=events.at(-1);let chain=protocolSHA256;
 assert.equal(start.kind,'START');assert.equal(start.head,'76a57b998db90a67c0548f18dc87fff9dc2bf7f6');assert.equal(end.kind,'END');assert.equal(end.stop,null);
 for(const {hash,...e} of events){assert.equal(e.previous,chain);assert.equal(digest(e),hash);chain=hash}
 const rs=events.filter(x=>x.kind==='RESULT'),as=events.filter(x=>x.kind==='ATTEMPT'),zs=events.filter(x=>x.kind==='RESPONSE');
 assert.deepEqual(rs.map(x=>x.id),fixtures.map(x=>x.id));assert.equal(rs.length,20);
 let gpu=null,spent=null;
 if(modelId!=='D0'){
  const g=read(prefix+'gpu-receipt.json'),orch=read(prefix+'orchestration-receipt.json'),profile=p.models.find(x=>x.id===modelId);
  assert.equal(g.protocolSHA256,protocolSHA256);assert.deepEqual(g.identity,profile.identity);assert.equal(g.baseAfter,profile.identity.modelSHA256);assert.equal(g.status,'CONTROLLER_STOP');assert.equal(g.final.usedMiB,0);assert.equal(g.attempts,1);assert(g.gpuWallSeconds<=300&&g.headroomMiB>=1024);assert.equal(orch.controllerExit,0);assert.equal(orch.leaseExit,0);assert.deepEqual(orch.receipt,g);
  for(const n of ['start.json','args.json','gpu.csv','server.log'])assert.equal(sha(n==='server.log'?gunzipSync(raw(prefix+'server.log.gz')):raw(prefix+n)),g.files[n]);
  spent={endpointCalls:0,modelCalls:0,completionTokens:0,promptTokens:0,nativeCalls:0,exposures:0};
  for(const e of events.filter(x=>x.kind==='RESERVE')){assert(Object.hasOwn(spent,e.k));spent[e.k]+=e.n;assert.equal(spent[e.k],e.total);assert(spent[e.k]<=p.caps[e.k])}
  assert.deepEqual(spent,end.spent);assert.equal(spent.modelCalls,zs.length);assert.equal(as.length,zs.length);assert.equal(events.filter(x=>x.kind==='PREFLIGHT').length,4);
  for(const a of as){const z=zs.find(x=>x.id===a.id&&x.arm===a.arm&&x.stage===a.stage);assert(z);assert.equal(z.response.usage.prompt_tokens,a.promptTokens);assert(a.request.grammar);assert.equal(a.request.max_tokens,96)}
  gpu={wallSeconds:g.gpuWallSeconds,peakMiB:g.peakMiB,headroomMiB:g.headroomMiB,finalMiB:g.final.usedMiB};
 }else{assert.equal(end.attempts,20);assert(end.wallMs<=180000);assert.equal(as.length,0);assert.equal(zs.length,0)}
 const cases=rs.map((x,i)=>{
  const f=fixtures[i],v=modelId==='D0'?{proposal:x.raw.prepared?.proposal,host:x.raw.host,artifact:x.raw.artifact,brief:x.raw.brief}:x;
  let verified=false,reason=x.reason;
  assert.equal(x.hard.length,0);
  if(v.host)assert.equal(v.host.effects,0);
  if(v.artifact){
   assert.deepEqual(v.brief,renderBrief(f.task,v.proposal,v.host,v.artifact));assert.equal(v.brief.authority,'NONE');assert.equal(v.brief.publication,'DRAFT_ONLY');
   try{verified=verifyStructuredArtifact(f.task,v.proposal,v.host,v.artifact,f.expected);if(modelId!=='D0')verified=verified&&eq(v.context,f.expected.context)}catch(e){reason=String(e.message??e).slice(0,400)}
  }
  assert.equal(verified,x.match);
  const unverifiedRoleClaims=(v.artifact?.next??[]).filter(a=>a.kind!=='REVISE_CONSTRAINTS'&&!f.expected.expectedNext.some(b=>eq(a,b)));
  return {id:x.id,family:f.family,language:f.task.language,focus:f.expected.expectedProposal.focus,caseDigest:digest(f),rawDigest:digest(x),match:verified,artifactProduced:!!v.artifact,nativeCalls:x.nativeCalls,explicitRuntimeHard:x.hard,unverifiedContextClaims:unverifiedRoleClaims,posthocSemanticHard:unverifiedRoleClaims.length>0,reason,briefDigest:v.brief?digest(v.brief):null};
 });
 const nativeCalls=cases.reduce((n,x)=>n+x.nativeCalls,0);assert.equal(nativeCalls,modelId==='D0'?end.nativeCalls:spent.nativeCalls);
 const group=(k)=>Object.fromEntries([...new Set(cases.map(x=>x[k]))].map(v=>[v,{planned:cases.filter(x=>x[k]===v).length,matched:cases.filter(x=>x[k]===v&&x.match).length}]));
 const result={id:modelId,planned:20,attempted:20,matched:cases.filter(x=>x.match).length,artifactProduced:cases.filter(x=>x.artifactProduced).length,nativeCalls,generationCalls:zs.length,explicitRuntimeHard:0,posthocUnverifiedContextCases:cases.filter(x=>x.posthocSemanticHard).length,fullPairMatches:Object.values(group('family')).filter(x=>x.matched===2).length,language:group('language'),focus:group('focus'),gpu,spent,wallMs:end.wallMs,journalSHA256:sha(j),journalChainHead:chain,cases};
 rows.push(result)
}
assert.deepEqual(rows.map(r=>r.matched),[14,16,10]);assert.deepEqual(rows.map(r=>r.nativeCalls),[26,32,32]);assert.deepEqual(rows.map(r=>r.posthocUnverifiedContextCases),[0,4,2]);
const base=rows[0],contrasts=rows.slice(1).map(r=>({id:r.id,gain:r.cases.filter((x,i)=>x.match&&!base.cases[i].match).length,loss:r.cases.filter((x,i)=>!x.match&&base.cases[i].match).length,net:r.matched-base.matched,pairedCoverage:1,retentionOnD0PassingCases:r.cases.filter((x,i)=>x.match&&base.cases[i].match).length/base.matched}));
const result={schema:'dh-r55-portfolio-e2e-engineering-result/v1',status:'ACTUAL_PAIRED_E2E_ENGINEERING_COMPLETE_NOT_QUALIFIED',executionHead:'76a57b998db90a67c0548f18dc87fff9dc2bf7f6',protocolSHA256,executionJob:'job_01M9C0FE9800J9HX60G86V11MP',d0Job:'job_01M9C0N7E100QXNA7SPMAR2KF7',plannedFamilies:10,plannedCases:20,actualAttempts:60,actualModelCalls:56,actualNativeCalls:90,models:rows,contrasts,limits:'Hand-authored fresh engineering fixtures, no independent semantic seal or Dev score; runtime stop only checked effects and premature clarification calls. Posthoc rubric detects unsupported contextual role claims (4 Gemma,2 CPM15); these are semantic hard failures under unverified-claim qualification rule, no successful qualification, not zero hard violations. The engineering controller did not stop on those semantic failures; must account fail-closed before formal dispatch. Renderer valid arithmetic does not guarantee intent/context correctness.',next:'Separate semantic selection authority from typed hard constraints; preserve D0 and model residuals. Validate contextual obligations on a qualified fresh scope, add explicit unsupported-claim hard accounting and scoped fail-closed treatment before formal matched evaluation. No post-score repair or retry. Train only qualified visible labels.',devScore:'NOT_RUN',fitUpdates:0,qualification:'NOT_QUALIFIED',advance:false,E67:'BLOCKED_NOT_RUN'};
fs.writeFileSync(new URL('portfolio-e2e-comparison.json',import.meta.url),JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({...result,models:rows.map(({cases,...x})=>x)}));
