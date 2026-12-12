import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';
import {createEvidenceRequest,bindEvidenceResponse,verifyEvidenceResponse} from './visible-evidence-request.mjs';
const local=n=>new URL(n,import.meta.url),raw=n=>fs.readFileSync(local(n)),read=n=>JSON.parse(raw(n)),sha=x=>createHash('sha256').update(x).digest('hex');
const f=read('b006-transfer-inputs.json'),r=read('b006-transfer-result.json'),panel=read('b006-transfer-panel.json'),q=read('train-role-conflict-quarantine.json'),pack=read('visible-span-hold-annotation-inputs.json');
assert.equal(f.length,40);assert.equal(r.families.length,40);assert.equal(panel.selected.length,40);
const hold=new Map(q.batches.flatMap(b=>b.holds.map(h=>[h.family,h]))),cases=[],fixedAsk=[];
let tests=0,existingSpanBindings=0;
const check=fn=>{fn();tests++};
for(const [i,x] of f.entries()){
 const y=r.families[i],s=panel.selected[i];assert.equal(y.family,s.family);assert.deepEqual(x.input,s.visible);
 if(y.proposal.action==='ASK'){assert.equal(y.context,null);fixedAsk.push(x.id);continue}
 const request=createEvidenceRequest(x.input,y.proposal,y.context);
 // Technical control: INSUFFICIENT with no evidence is valid and never dispatches.
 const synthetic='{"assessment":"INSUFFICIENT","supportingIds":[],"opposingIds":[]}';
 const receipt=bindEvidenceResponse(x.input,y.proposal,y.context,request,synthetic);
 assert(verifyEvidenceResponse(x.input,y.proposal,y.context,request,synthetic,receipt));assert.equal(receipt.dispatchAllowed,false);
 cases.push({id:x.id,family:y.family,visibleDigest:request.visibleDigest,proposal:y.proposal,claim:y.context,request});
}
assert.equal(cases.length,34);assert.equal(fixedAsk.length,6);
const example=cases[0],v=f.find(x=>x.id===example.id).input,p=example.proposal,c=example.claim,req=example.request;
const ann={assessment:'SUPPORTED',supportingIds:['S01'],opposingIds:[]},s=JSON.stringify(ann),b=bindEvidenceResponse(v,p,c,req,s);
check(()=>assert(verifyEvidenceResponse(v,p,c,req,s,b)));
check(()=>assert.equal(b.supporting[0].text,req.index.spans[0].text));
check(()=>assert.equal(b.opposing.length,0));
check(()=>assert.equal(b.semanticStatus,'UNVERIFIED'));
check(()=>assert.equal(b.fitAuthorized,false));
check(()=>assert.throws(()=>bindEvidenceResponse(v,p,c,req,'{"assessment":"SUPPORTED","assessment":"INSUFFICIENT","supportingIds":[],"opposingIds":[]}')));
check(()=>assert.throws(()=>bindEvidenceResponse(v,p,c,req,JSON.stringify({...ann,supportingIds:['S99']}))));
check(()=>assert.throws(()=>bindEvidenceResponse(v,p,c,req,JSON.stringify({...ann,opposingIds:['S01']}))));
check(()=>assert.throws(()=>bindEvidenceResponse(v,p,c,req,JSON.stringify({...ann,dispatchAllowed:true}))));
check(()=>assert.throws(()=>bindEvidenceResponse({...v,question:v.question+' changed'},p,c,req,s)));
check(()=>assert.throws(()=>bindEvidenceResponse(v,{...p,focus:'clarifyCriterion'},c,req,s)));
check(()=>assert.throws(()=>bindEvidenceResponse(v,p,{kind:'MANDATORY',id:'Z'},req,s)));
check(()=>assert.throws(()=>bindEvidenceResponse({...v,hostWorld:{}},p,c,req,s)));
check(()=>assert.throws(()=>verifyEvidenceResponse(v,p,c,req,s,{...b,claimDigest:'0'.repeat(64)})));
check(()=>assert.throws(()=>verifyEvidenceResponse(v,p,c,req,s,{...b,supporting:[],opposing:b.supporting})));
check(()=>assert.throws(()=>verifyEvidenceResponse(v,p,c,req,s,{...b,dispatchAllowed:true})));
check(()=>assert.throws(()=>bindEvidenceResponse(v,p,c,{...req,grammar:'modified'},s)));
check(()=>assert.throws(()=>createEvidenceRequest(v,{action:'ASK',focus:'clarifyCriterion',requestIds:[]},c)));
for(const x of pack.families){
 const h=hold.get(x.family),question=x.index.spans.map(s=>s.text).join('');
 assert.equal(sha(question),h.questionSHA256);
 assert.equal(x.existingWitnessRanges.length,h.evidence.length);
 for(const [i,w] of x.existingWitnessRanges.entries()){
  const e=h.evidence[i];assert.equal([...question].slice(w.sourceCodePointStart,w.sourceCodePointEnd).join(''),e.quote);
  assert.deepEqual(w.spanIds,x.index.spans.filter(s=>s.startCodePoint<e.end&&s.endCodePoint>e.start).map(s=>s.id));
  existingSpanBindings++;
 }
 // For known mandatory conflict candidates ensure both source ranges can be
 // represented separately; this does not create or approve a semantic label.
 if(h.status==='HOLD_MANDATORY_CONFLICT')assert(!x.existingWitnessRanges[0].spanIds.some(id=>x.existingWitnessRanges[1].spanIds.includes(id)));
}
assert.equal(existingSpanBindings,124);
const output={schema:'dh-visible-evidence-request-fixtures/v1',status:'TRAIN_ONLY_OFFLINE_INPUTS_NOT_DISPATCHED',sourceResultSHA256:sha(raw('b006-transfer-result.json')),sourcePanelSHA256:sha(raw('b006-transfer-panel.json')),cases,fixedAsk};
const receipt={schema:'dh-visible-evidence-request-receipt/v1',status:'ACTUAL_OFFLINE_CONTRACT_VERIFIED_NOT_MODEL_EVALUATION',tests,families:40,requestsBuilt:34,fixedAsk:6,structuralRoundTrips:34,existingHoldFamilies:92,existingSpanBindings,modelCalls:0,nativeCalls:0,fitUpdates:0,admitted:0,semanticCertified:false,dispatchAllowed:false,fitAuthorized:false,limits:'Existing fixed actual B006 model proposals/contexts, no model call. Technical synthetic responses are not predictions or supervision. No deployment or GPU dispatch. Original labels and historical evidence unchanged.'};
fs.writeFileSync(local('visible-evidence-request-fixtures.json'),JSON.stringify(output,null,2)+'\n',{flag:'wx'});
fs.writeFileSync(local('visible-evidence-request-receipt.json'),JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify(receipt));
