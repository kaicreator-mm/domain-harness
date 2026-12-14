import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';
import {requestFor,aggregate} from './evidence-polarity.mjs';
import {digest} from '../r52-dm2-compact/compact.mjs';
const local=n=>new URL(n,import.meta.url),raw=fs.readFileSync(local('polarity-supervision-candidates.json')),p=JSON.parse(raw),sha=x=>createHash('sha256').update(x).digest('hex');
assert.equal(p.fitAuthorized,false);assert.equal(p.admitted,0);
assert.deepEqual(p.counts,{sourceCases:240,sourceFamilies:120,matchedFamilies:120,unmatchedFamilies:0,claims:240,explicitConflictFamilies:16,templateGroups:12,spans:866,candidateSupport:172,candidateOppose:172,unreviewedSpans:522});
const ids=new Set(),cases=new Set(),counts={};
for(const f of p.families){
 assert.equal(f.caseIds.length,2);for(const id of f.caseIds){assert(!cases.has(id));cases.add(id)}
 const es=p.examples.filter(x=>x.lineage.family===f.family);assert.equal(es.length,2);assert.deepEqual(es.map(x=>x.id),f.exampleIds);
 assert.deepEqual(es[0].input,es[1].input);assert.deepEqual(es[0].proposal,es[1].proposal);
 for(const e of es){
  assert(!ids.has(e.id));ids.add(e.id);assert.equal(e.fitEligible,false);assert.equal(e.annotationStatus,'AUTHOR_CANDIDATE_PARTIAL_REVIEW_REQUIRED');
  assert.equal(digest(e.input),f.visibleDigest);assert.equal(sha(e.input.question),f.questionSHA256);
  const r=requestFor(e.input,e.proposal,e.claim);assert.equal(r.index.spans.length,e.spans.length);
  for(const [i,s] of e.spans.entries()){const t=r.index.spans[i];assert.equal(s.id,t.id);assert.equal(s.text,t.text);assert.equal(s.startUTF16,t.startUTF16);assert.equal(s.endUTF16,t.endUTF16);assert.equal(e.input.question.slice(s.startUTF16,s.endUTF16),s.text)}
  assert(e.witnesses.every(w=>e.input.question.slice(w.start,w.end)===w.quote));
  assert.equal(aggregate(e.spans.filter(s=>s.candidate!==null).map(s=>s.candidate)),e.knownEvidenceAggregate);
  counts[e.knownEvidenceAggregate]=(counts[e.knownEvidenceAggregate]??0)+1;
 }
 for(const [i,x] of es[0].spans.entries()){const y=es[1].spans[i];assert.equal(x.id,y.id);assert.equal(x.candidate===null?null:x.candidate==='SUPPORT'?'OPPOSE':x.candidate==='OPPOSE'?'SUPPORT':'UNCERTAIN',y.candidate)}
 if(f.explicitConflict)assert(es.every(e=>e.knownEvidenceAggregate==='CONFLICT'));
}
assert.equal(ids.size,240);assert.equal(cases.size,240);assert.deepEqual(counts,{SUPPORTED:104,UNRESOLVED:104,CONFLICT:32});
const receipt={status:'ACTUAL_SOURCE_CANDIDATE_STRUCTURAL_CHECK_PASS',candidateSHA256:sha(raw),families:120,claims:240,caseIds:240,knownEvidenceAggregates:counts,fullSemanticLabels:false,fitAuthorized:false,admitted:0};
fs.writeFileSync(local('polarity-supervision-candidate-receipt.json'),JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify(receipt));
