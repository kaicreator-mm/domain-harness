import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {digest} from '../r52-dm2-compact/compact.mjs';
import {aggregate} from '../r55-catalog/evidence-polarity.mjs';
import {predict} from '../r55-catalog/polarity-template-baseline.mjs';
const here=new URL('.',import.meta.url),raw=n=>fs.readFileSync(new URL(n,here)),read=n=>JSON.parse(raw(n)),sha=b=>createHash('sha256').update(b).digest('hex');
const p=read('residual01-model-diagnostic-protocol.json'),pack=read('residual01-model-diagnostic-inputs.json'),ref=read('residual01-independent-reference.json'),protocolSHA256=sha(raw('residual01-model-diagnostic-protocol.json'));
assert.equal(sha(raw('residual01-independent-reference.json')),p.referenceSHA256);
assert.equal(sha(raw('residual01-model-diagnostic-inputs.json')),p.pins['residual01-model-diagnostic-inputs.json']);
const byId=new Map(ref.rows.map(r=>[r.id,r])),codes={S:'SUPPORT',O:'OPPOSE',I:'IRRELEVANT',U:'UNCERTAIN'};
assert.equal(pack.rows.length,48);assert.equal(pack.selection.length,12);
const groups=new Map(pack.selection.flatMap(g=>g.ids.map(id=>[id,g])));
const refs=pack.rows.map(r=>{const t=byId.get(r.id),g=groups.get(r.id);assert(t&&g);assert.equal(t.taskDigest,r.taskDigest);assert.equal(t.component,g.component);assert.equal(t.causalGroupId,g.group);assert.deepEqual(t.spanIds,r.modelInput.spans.map(s=>s.id));assert.deepEqual(t.claims.map(c=>c.key),r.modelInput.claims.map(c=>c.claimKey??c.claimId));return t});
const blank=()=>({expressions:0,claims:0,spans:0,validExpressions:0,validClaims:0,matchedSpans:0,matchedVectors:0,matchedAggregates:0,substantive:0,substantiveMatched:0,conflicts:0,conflictsRetained:0,confusion:{},perLabel:{}});
function count(s,k){s[k]=(s[k]??0)+1}
function score(name,preds,subset=false){
 const total=blank(),domains={},components={},family={},rows=[];
 for(const [i,r] of pack.rows.entries()){
  const t=refs[i],g=groups.get(r.id),v=preds.get(r.id),s=[total,domains[g.domain]??=blank(),components[g.component]??=blank()];
  const f=family[g.group]??={expressions:0,allExact:0};
  const indices=t.claims.map((_,j)=>j).filter(j=>!subset||(g.domain==='catalog'&&['NONE','MANDATORY','CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED'].includes(r.modelInput.claims[j].claim?.kind)));
  if(!indices.length)continue;
  const valid=v!==undefined&&Array.isArray(v)&&v.length===t.claims.length&&indices.every(j=>Array.isArray(v[j])&&v[j].length===t.spanIds.length&&v[j].every(x=>Object.values(codes).includes(x)));
  f.expressions++;for(const a of s){a.expressions++;a.validExpressions+=Number(valid)}
  let exact=true;
  for(const j of indices){
   const c=t.claims[j],got=valid?v[j]:null,ok=!!got&&digest(got)===digest(c.labels);
   exact&&=ok;
   for(const a of s){
    a.claims++;a.spans+=c.labels.length;a.validClaims+=Number(valid);a.matchedVectors+=Number(ok);a.matchedAggregates+=Number(valid&&aggregate(got)===c.assessment);
    if(c.assessment==='CONFLICT'){a.conflicts++;a.conflictsRetained+=Number(valid&&aggregate(got)==='CONFLICT')}
    for(const [k,l] of c.labels.entries()){
     const pred=got?.[k]??'INVALID_OR_NOT_RUN';a.matchedSpans+=Number(pred===l);count(a.confusion,l+'->'+pred);
     const cl=a.perLabel[l]??={expected:0,predictedCorrect:0};cl.expected++;cl.predictedCorrect+=Number(pred===l);
     if(l!=='IRRELEVANT'){a.substantive++;a.substantiveMatched+=Number(pred===l)}
    }
   }
  }
  f.allExact+=Number(exact);rows.push({id:r.id,valid,allExact:exact,scoredClaims:indices.length});
 }
 return {name,total,domains,components,wholeGroupsExact:Object.values(family).filter(f=>f.expressions===4&&f.allExact===4).length,wholeGroupsScored:Object.values(family).filter(f=>f.expressions===4).length,rows};
}
const none=new Map(pack.rows.map(r=>[r.id,r.modelInput.claims.map(()=>r.modelInput.spans.map(()=> 'IRRELEVANT'))]));
const frozen=new Map(pack.rows.filter(r=>r.modelInput.domain==='catalog').map(r=>[r.id,r.modelInput.claims.map(c=>['NONE','MANDATORY','CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED'].includes(c.claim.kind)?predict(r.modelInput.task.question,r.modelInput.spans,c.claim):null)]));
const baseline={allIrrelevant:score('ALL_IRRELEVANT_NULL_CONTROL',none),frozen:score('FROZEN_TEMPLATE_SUPPORTED_CLAIM_SUBSET',frozen,true)};
function readActual(dir){
 const get=n=>fs.readFileSync(path.join(dir,n)),j=get('residual01-model-diagnostic-actual.jsonl'),events=j.toString().trim().split('\n').map(JSON.parse),start=events[0],end=events.at(-1),g=JSON.parse(get('gpu-receipt.json')),orch=JSON.parse(get('orchestration-receipt.json'));
 assert.equal(start.kind,'START');assert.equal(start.protocolSHA256,protocolSHA256);assert.equal(start.head,'e35e6110671bf79e2fd8eb531be42039fc3e91ee');assert.equal(end.kind,'END');
 const model=p.models.find(x=>x.id===start.modelId);assert(model);let chain=protocolSHA256;
 for(const {hash,...e} of events){assert.equal(e.previous,chain);assert.equal(digest(e),hash);chain=hash}
 assert.equal(g.protocolSHA256,protocolSHA256);assert.deepEqual(g.identity,model.identity);assert.equal(g.baseAfter,model.identity.modelSHA256);assert.deepEqual(orch.receipt,g);
 for(const [n,h] of Object.entries(g.files)){const staged=path.join(dir,n);const candidates=Object.entries(p.pins).filter(([k,v])=>path.basename(k)===n&&v===h);const b=fs.existsSync(staged)?fs.readFileSync(staged):n==='residual01-model-diagnostic-protocol.json'?raw(n):candidates.length===1?raw(candidates[0][0]):null;assert(b,`MISSING_PINNED_FILE:${n}`);assert.equal(sha(b),h,n)}
 const spent={endpointCalls:0,modelCalls:0,completionTokens:0,promptTokens:0,exposures:0};
 for(const e of events.filter(x=>x.kind==='RESERVE')){assert(Object.hasOwn(spent,e.k)&&Number.isSafeInteger(e.n)&&e.n>=0);spent[e.k]+=e.n;assert.equal(spent[e.k],e.total);assert(spent[e.k]<=p.caps[e.k])}
 assert.deepEqual(spent,end.spent);
 const unique=k=>{const a=events.filter(x=>x.kind===k),m=new Map(a.map(x=>[x.id,x]));assert.equal(m.size,a.length);assert(a.every(x=>groups.has(x.id)));return m};
 const attempts=unique('ATTEMPT'),responses=unique('RESPONSE'),results=unique('RESULT'),notRun=unique('NOT_RUN'),preds=new Map();
 assert.equal(results.size+notRun.size,pack.rows.length);assert([...results.keys()].every(id=>!notRun.has(id)));
 assert.equal(attempts.size,spent.modelCalls);assert(responses.size<=attempts.size);
 for(const [id,e] of responses){const a=attempts.get(id);assert(a);assert.equal(e.response.usage.prompt_tokens,a.promptTokens);assert(e.response.usage.completion_tokens<=160)}
 for(const [id,r] of results){
  if(r.status!=='BOUND_UNVERIFIED')continue;
  const e=responses.get(id),x=pack.rows.find(x=>x.id===id);assert(e);assert.equal(e.response.choices[0].finish_reason,'stop');const v=JSON.parse(e.response.choices[0].message.content);assert.deepEqual(v,r.vectors);assert.equal(v.length,x.modelInput.spans.length);assert(v.every(s=>typeof s==='string'&&s.length===x.modelInput.claims.length&&/^[SOIU]+$/.test(s)));
  preds.set(id,x.modelInput.claims.map((_,i)=>v.map(s=>codes[s[i]])));
 }
 const resourcePass=g.status==='CONTROLLER_STOP'&&g.attempts===1&&g.final?.usedMiB===0&&g.gpuWallSeconds<=300&&g.headroomMiB>=1024&&orch.controllerExit===0&&orch.leaseExit===0;
 return {modelId:model.id,journalSHA256:sha(j),chainHead:chain,resourcePass,complete:resourcePass&&end.stop===null&&attempts.size===48&&responses.size===48,spent,stop:end.stop,attempts:attempts.size,responses:responses.size,valid:preds.size,gpu:{wallSeconds:g.gpuWallSeconds,peakMiB:g.peakMiB,finalMiB:g.final?.usedMiB},full:score(model.id,preds),matchedSubset:score(model.id,preds,true)};
}
const missing=score('TEST_MISSING_ALL',new Map());assert.equal(missing.total.matchedSpans,0);assert.equal(missing.total.validExpressions,0);assert.equal(missing.total.expressions,48);const exact=score('TEST_REFERENCE_ECHO_NOT_MODEL',new Map(refs.map(r=>[r.id,r.claims.map(c=>c.labels)])));assert.equal(exact.total.matchedSpans,exact.total.spans);assert.equal(exact.wholeGroupsExact,12);
const mode=process.argv[2];assert(['baseline','actual'].includes(mode));
const output={schema:'dh-r55-residual01-diagnostic-assessment/v1',status:mode==='actual'?'ACTUAL_JOURNAL_ASSESSED_NOT_QUALIFIED':'CPU_BASELINE_COMPLETE_GPU_NOT_EXECUTED',protocolSHA256,groups:12,expressions:48,baseline,assessorControls:{missingAllFailsFixedDenominator:true,exactReferenceEchoPassesScoringOnly:true},...(mode==='actual'?{actual:readActual(process.argv[3])}:{}),fitAuthorized:false,admitted:0,dev:'NOT_READ',heldout:'NOT_READ',limits:'Risk-enriched source-only diagnostic. Null and old template are not a strong new semantic comparator. Exact-echo control is scorer verification only, not model output.'};
console.log(JSON.stringify(output,null,2));
