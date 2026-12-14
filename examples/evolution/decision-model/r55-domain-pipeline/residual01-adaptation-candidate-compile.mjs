import fs from 'node:fs';import path from 'node:path';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {digest,validateTask,bind} from '../r52-dm2-compact/compact.mjs';import {indexQuestion} from '../r55-catalog/visible-span-index.mjs';
const [src,out]=process.argv.slice(2),read=p=>JSON.parse(fs.readFileSync(p)),raw=n=>fs.readFileSync(new URL(n,import.meta.url)),local=n=>JSON.parse(raw(n)),sha=b=>createHash('sha256').update(b).digest('hex');
const receipt=read(path.join(src,'receipt.json'));assert.equal(sha(fs.readFileSync(path.join(src,'receipt.json'))),'99752b10bf729a51e5cee08dbf33addc51a27d721b947efd96d74ada5dd7c72f');
for(const [n,v] of Object.entries(receipt.files)){const b=fs.readFileSync(path.join(src,n));assert.equal(b.length,v.bytes);assert.equal(sha(b),v.sha256)}
const source=read(path.join(src,'visible-inputs.json')),annotations=read(path.join(src,'author-annotations.json')),ledger=read(path.join(src,'contrast-ledger.json'));
const wanted=new Set(['catalog_role_reversal','catalog_explicit_none_vs_caution']),selected=ledger.filter(g=>wanted.has(g.recipeId));assert.equal(selected.length,16);
const ids=new Set(selected.flatMap(g=>[...g.armAVisibleIds,...g.armBVisibleIds]));assert.equal(ids.size,64);
const aById=new Map(annotations.map(x=>[x.visibleId,x])),gById=new Map(selected.map(x=>[x.causalGroupId,x]));
const old=raw('residual01-model-diagnostic-controller.mjs').toString(),start=old.indexOf('const instruction='),end=old.indexOf('async function tok(');assert(start>=0&&end>start);
const build=Function('assert','digest','indexQuestion',old.slice(start,end)+'\nreturn requestFor;')(assert,digest,indexQuestion);
const panel=local('residual01-model-diagnostic-inputs.json'),catalog=panel.rows.find(r=>r.modelInput.domain==='catalog').modelInput.claims;assert.equal(catalog.length,10);
const historic=local('residual01-portfolio-inputs.json');for(const r of panel.rows){const f=build(r),h=historic.rows.find(x=>x.id===r.id);assert.deepEqual(f.messages,h.request.messages);assert.equal(f.grammar,h.request.grammar)}
const prior=local('residual01-visible-model-inputs.json').rows,priorQ=new Set(prior.map(x=>x.modelInput.task.question.normalize('NFKC').trim().toLowerCase())),priorT=new Set(prior.filter(x=>x.modelInput.domain==='catalog').map(x=>digest(x.modelInput.task.requests)));
const rows=[],mapped=[],compiled=[],lineage=[],groups=new Map();
const mapping={MANDATORY_A:'MANDATORY:A',MANDATORY_B:'MANDATORY:B',NO_TRANSFER:'NO_TRANSFER_BETWEEN_PREVIEWS'};
for(const x of source.filter(x=>ids.has(x.visibleId))){
 const a=aById.get(x.visibleId),g=gById.get(a.causalGroupId);assert(g&&a.domain==='catalog'&&a.formalSlot===null&&a.fitEligible===false&&a.postCallNativeResult===null);
 validateTask(x.task);bind(x.task,a.candidateProposal);assert.equal(digest(x.task),a.canonicalTaskDigest);assert.deepEqual(indexQuestion(x.task.question),x.visibleSpanIndex);assert.equal(x.task.language,a.language);
 const taskDigest=digest(x.task),spans=x.visibleSpanIndex.spans,modelInput={domain:'catalog',task:x.task,spans:spans.map(s=>({id:s.id,text:s.text})),claims:catalog};
 const r={id:x.visibleId,taskDigest,modelInput};const f=build(r);
 assert.equal(f.n,10);assert.equal(f.m,3);assert(!priorQ.has(x.task.question.normalize('NFKC').trim().toLowerCase()));assert(!priorT.has(digest(x.task.requests)));
 rows.push({id:r.id,taskDigest,spanIndex:x.visibleSpanIndex,modelInput});compiled.push({id:r.id,taskDigest,messages:f.messages,grammar:f.grammar,expectedOutputShape:[3,10]});
 // Map only unambiguous matching author claim definitions; never fill missing positions with I.
 const claims=a.atomicClaims.map(c=>{
  const key=mapping[c.claimId]??(c.claimId==='NONE_OBLIGATION'&&a.recipeId==='catalog_explicit_none_vs_caution'?'NONE':null);
  assert.equal(c.polarityVector.length,spans.length);return {sourceClaimId:c.claimId,targetClaimKey:key,sourceClaimText:c.claimText,labels:c.polarityVector,status:key?'AUTHOR_CANDIDATE_ONLY':'NARROWER_SOURCE_CLAIM_NOT_EQUIVALENT'};
 });
 mapped.push({id:r.id,taskDigest,spanIds:spans.map(s=>s.id),claims,unannotatedTargetClaims:catalog.filter(c=>!claims.some(a=>a.targetClaimKey===c.claimKey)).map(c=>c.claimKey),fitEligible:false});
 lineage.push({id:r.id,taskDigest,causalGroupId:g.causalGroupId,sourceCausalGroupId:g.sourceCausalGroupId,recipeId:a.recipeId,parentMechanism:a.parentMechanism,language:a.language,arm:a.arm,typedRequestDigest:digest(x.task.requests),status:'SAME_MECHANISM_NEW_GROUP_CANDIDATE_NOT_SEALED'});
 if(!groups.has(g.causalGroupId))groups.set(g.causalGroupId,[]);groups.get(g.causalGroupId).push(r.id);
}
assert.equal(rows.length,64);assert.equal(groups.size,16);assert([...groups.values()].every(a=>a.length===4));
const files={};fs.mkdirSync(out,{recursive:true});
function write(n,x){const b=Buffer.from(JSON.stringify(x,null,2)+'\n');fs.writeFileSync(path.join(out,n),b);files[n]={sha256:sha(b),bytes:b.length}}
write('visible-review-panel.json',{schema:'dh-r55-adaptation-source-only-panel/v1',rows,claims:640,positions:1920,sourceStatus:'CANDIDATE_NOT_SEALED',fitAuthorized:false});
write('candidate-label-map.json',{schema:'dh-r55-adaptation-partial-author-map/v1',rows:mapped,fitAuthorized:false});
write('compiled-inputs.json',{schema:'dh-r55-adaptation-compiled-input/v1',rows:compiled,fitAuthorized:false});
write('lineage-register.json',{schema:'dh-r55-adaptation-lineage/v1',rows:lineage,groups:16,fitAuthorized:false});
const mappedPositions=mapped.reduce((n,r)=>n+r.claims.filter(c=>c.targetClaimKey).reduce((n,c)=>n+c.labels.length,0),0);
assert.equal(mappedPositions,384);
const outReceipt={schema:'dh-r55-adaptation-candidate-compile/v1',status:'SOURCE_BOUND_REQUESTS_COMPILED_PARTIAL_AUTHOR_LABELS_NOT_FIT_ELIGIBLE',sourceReceiptSHA256:'99752b10bf729a51e5cee08dbf33addc51a27d721b947efd96d74ada5dd7c72f',groups:16,expressions:64,claims:640,positions:1920,mappedAuthorPositions:mappedPositions,unannotatedPositions:1920-mappedPositions,requestParityHistorical:48,files,fitAuthorized:false,admitted:0,formalSlotsAdded:0,limits:'Only exact equivalent author claim definitions mapped. Role recipe NONE_OBLIGATION is narrower than target NONE and deliberately not mapped. No fill of absent labels. Same-mechanism research candidate, not independent eval. Fresh source-only review and disjoint-group evaluation required.'};
write('receipt.json',outReceipt);console.log(JSON.stringify(outReceipt));
