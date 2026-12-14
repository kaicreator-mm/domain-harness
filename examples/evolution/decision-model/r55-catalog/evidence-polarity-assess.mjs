import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {join} from 'node:path';import {digest} from '../r52-dm2-compact/compact.mjs';import {requestFor,bindPolarity} from './evidence-polarity.mjs';
const local=n=>new URL(n,import.meta.url),raw=n=>fs.readFileSync(local(n)),read=n=>JSON.parse(raw(n)),sha=x=>createHash('sha256').update(x).digest('hex'),dir=process.argv[2],get=n=>fs.readFileSync(join(dir,n)),json=n=>JSON.parse(get(n));
const p=read('evidence-polarity-protocol.json'),pack=read('visible-evidence-request-fixtures.json'),source=read('b006-transfer-inputs.json'),old=read('b006-transfer-result.json'),holds=read('visible-span-hold-annotation-inputs.json'),protocolSHA256=sha(raw('evidence-polarity-protocol.json'));
const g=json('gpu-receipt.json'),o=json('orchestration-receipt.json');
assert.equal(g.protocolSHA256,protocolSHA256);assert.deepEqual(g.identity,p.models[0].identity);assert.deepEqual(g,o.receipt);assert.equal(g.baseAfter,g.identity.modelSHA256);assert.equal(g.attempts,1);assert.equal(g.status,'CONTROLLER_STOP');assert.equal(g.final.usedMiB,0);assert(g.gpuWallSeconds<=p.caps.gpuSeconds&&g.headroomMiB>=1024);
assert.equal(o.controllerExit,0);assert.equal(o.leaseExit,0);assert(o.journalExists);
for(const n of ['admission.json','start.json','args.json','gpu.csv','server.log'])assert.equal(sha(get(n)),g.files[n]);
const journal=get('evidence-polarity-actual.jsonl'),events=journal.toString().trim().split('\n').map(JSON.parse),start=events[0],end=events.at(-1);
assert.equal(start.kind,'START');assert.equal(start.head,'82e27245a4fbb991fce62f792f1f36ff02362149');assert.equal(start.protocolSHA256,protocolSHA256);assert.deepEqual(start.caps,p.caps);assert.equal(end.kind,'END');
let chain=protocolSHA256;const spent={endpointCalls:0,modelCalls:0,completionTokens:0,promptTokens:0,nativeCalls:0,exposures:0};
for(const {hash,...e} of events){assert.equal(e.previous,chain);assert.equal(digest(e),hash);chain=hash;if(e.kind==='RESERVE'){assert(Object.hasOwn(spent,e.k)&&Number.isSafeInteger(e.n)&&e.n>=0);spent[e.k]+=e.n;assert.equal(spent[e.k],e.total);assert(spent[e.k]<=p.caps[e.k])}}
assert.deepEqual(spent,end.spent);assert.equal(spent.nativeCalls,0);
const results=events.filter(e=>['RESULT','NOT_RUN'].includes(e.kind)),attempts=events.filter(e=>e.kind==='ATTEMPT'),responses=events.filter(e=>e.kind==='RESPONSE');
assert.deepEqual(results.map(x=>x.id),[...pack.fixedAsk,...pack.cases.map(x=>x.id)]);assert.equal(attempts.length,spent.modelCalls);assert.equal(new Set(attempts.map(x=>x.id)).size,attempts.length);assert.equal(new Set(responses.map(x=>x.id)).size,responses.length);
assert.equal(pack.fixedAsk.length,6);assert(results.slice(0,6).every(x=>x.status==='FIXED_ASK'));
const rows=[];
for(const f of pack.cases){
 const r=results.find(x=>x.id===f.id),a=attempts.find(x=>x.id===f.id),z=responses.find(x=>x.id===f.id),v=source.find(x=>x.id===f.id).input;
 const request=requestFor(v,f.proposal,f.claim);
 if(a){assert.deepEqual(a.request.messages,request.messages);assert.equal(a.request.grammar,request.grammar);assert.equal(a.request.seed,154);assert.equal(a.request.temperature,0);assert.equal(a.request.max_tokens,160)}
 if(z){assert(a);assert.equal(z.response.usage.prompt_tokens,a.promptTokens);assert(z.response.usage.completion_tokens<=160)}
 if(r.status==='BOUND_UNVERIFIED'){assert(z);assert.equal(z.response.choices[0].finish_reason,'stop');assert.deepEqual(r.receipt,bindPolarity(v,f.proposal,f.claim,request,z.response.choices[0].message.content));assert.equal(r.receipt.dispatchAllowed,false);assert.equal(r.receipt.fitAuthorized,false)}
 if(r.status==='INVALID_ANNOTATION'){assert(z);assert.throws(()=>bindPolarity(v,f.proposal,f.claim,request,z.response.choices[0].message.content))}
 const previous=old.families.find(x=>x.family===f.family),h=holds.families.find(x=>x.family===f.family),selected=(r.receipt?.rows??[]).filter(x=>['SUPPORT','OPPOSE'].includes(x.polarity)).map(x=>x.id);
 // Overlap with earlier known source ranges is descriptive, not correctness.
 const witnessOverlap=h?.existingWitnessRanges.map(w=>w.spanIds.some(id=>selected.includes(id)))??null;
 rows.push({id:f.id,family:f.family,stratum:previous.stratum,claim:f.claim,status:r.status??r.kind,assessment:r.receipt?.assessment??null,priorCandidateContextAgreement:previous.contextMatch,priorWitnessGrounded:previous.candidateGround?.status==='GROUNDED',knownWitnessRangeOverlap:witnessOverlap,receipt:r.receipt??null,reason:r.reason??null});
}
if(!end.stop){assert.equal(spent.exposures,40);assert.equal(responses.length,34);assert.equal(attempts.length,34)}
const count=(xs,k)=>Object.fromEntries([...new Set(xs.map(x=>x[k]))].map(v=>[v,xs.filter(x=>x[k]===v).length]));
const bound=rows.filter(x=>x.status==='BOUND_UNVERIFIED'),support=bound.filter(x=>x.assessment==='SUPPORTED');
const summary={plannedFamilies:40,fixedAsk:6,applicable:34,attempts:attempts.length,responses:responses.length,bound:bound.length,statuses:count(rows,'status'),assessments:count(bound,'assessment'),supportedPriorCandidateDisagreement:support.filter(x=>x.priorCandidateContextAgreement===false).length,supportedPriorCandidateAgreement:support.filter(x=>x.priorCandidateContextAgreement===true).length,knownRangeFamilies:rows.filter(x=>x.knownWitnessRangeOverlap!==null).length,allKnownRangesOverlapped:rows.filter(x=>x.knownWitnessRangeOverlap?.length&&x.knownWitnessRangeOverlap.every(Boolean)).length};
const prior=read('visible-evidence-native-result.json');assert.equal(prior.rows.length,rows.length);
const contrast={priorBound:prior.summary.bound,currentBound:bound.length,validityGains:rows.filter(x=>x.status==='BOUND_UNVERIFIED'&&prior.rows.find(y=>y.id===x.id).status!=='BOUND_UNVERIFIED').length,validityLosses:rows.filter(x=>x.status!=='BOUND_UNVERIFIED'&&prior.rows.find(y=>y.id===x.id).status==='BOUND_UNVERIFIED').length,polarityCounts:count(bound.flatMap(x=>x.receipt.rows),'polarity'),classifiedSpans:bound.reduce((n,x)=>n+x.receipt.rows.length,0)};
const out={contrast,schema:'dh-r55-evidence-polarity-diagnostic/v1',status:end.stop?'INCOMPLETE_TECHNICAL_DIAGNOSTIC':'COMPLETE_ACTUAL_ANNOTATION_UNVERIFIED',executionHead:start.head,protocolSHA256,journalSHA256:sha(journal),journalChainHead:chain,summary,spent,stop:end.stop,gpu:{wallSeconds:g.gpuWallSeconds,peakMiB:g.peakMiB,finalMiB:g.final.usedMiB},rows,fitUpdates:0,admitted:0,fitAuthorized:false,semanticCertified:false,dispatchAllowed:false,limits:'Same previously observed B006 train families, fixed proposal and claim. Ordered polarity vector and deterministic aggregation; prompt and grammar changed together, no pure weight effect. Structural binding only. Prior candidate labels and known witness overlaps are not independent semantic truth. No semantic acceptance, native dispatch, Dev/heldout or training.'};
fs.writeFileSync(local('evidence-polarity-result.json'),JSON.stringify(out,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify({...out,rows:undefined}));
