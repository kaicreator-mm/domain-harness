import fs from 'node:fs';import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {digest} from '../r52-dm2-compact/compact.mjs';
import {projectCandidate} from './contextual-proposal-projection.mjs';
const read=p=>JSON.parse(fs.readFileSync(p));
const sha=p=>createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const q=read(new URL('train-role-conflict-quarantine.json',import.meta.url));
const holds=new Set(q.batches.flatMap(b=>b.holds.map(h=>h.family)));
const [base,...roots]=process.argv.slice(2);assert.equal(roots.length,3);
const rows=[],counts={},reasons={},focuses={},claims={};let controls=0;let first;
for(const [i,path] of roots.entries()){
 const b=q.batches[i];assert.equal(sha(path),b.inputSHA256);
 const src=new Map(read(path).map(r=>[r.id,r]));
 const pack=read(base+'/BATCH-00'+b.batch+'.json');
 assert.equal(pack.length,src.size);
 const seen=new Set();
 for(const a of pack){const r=src.get(a.caseId);assert(r&&!seen.has(a.caseId));seen.add(a.caseId);
  const out=projectCandidate(r,a,holds);rows.push(out);counts[out.status]=(counts[out.status]??0)+1;
  if(out.reason)reasons[out.reason]=(reasons[out.reason]??0)+1;
  if(out.proposal){focuses[out.proposal.focus]=(focuses[out.proposal.focus]??0)+1;for(const c of out.claims)claims[c.kind]=(claims[c.kind]??0)+1;}
  if(!first&&out.status==='BOUND_RESEARCH_CANDIDATE'&&out.proposal.action==='PROPOSE')first={r,a};
  assert.equal(out.dispatchAllowed,false);assert.equal(out.fitAuthorized,false);
 }
}
const {r,a}=first;
const mutate=(f)=>{const c=structuredClone(a);f(c);return c};
const check=(fn)=>{fn();controls++};
check(()=>assert.throws(()=>projectCandidate(r,mutate(c=>c.canonicalVisibleTaskDigest='bad'),holds)));
check(()=>assert.throws(()=>projectCandidate(r,mutate(c=>c.businessFocus.authority='GRANTED'),holds)));
check(()=>assert.throws(()=>projectCandidate(r,mutate(c=>c.businessFocus.verbatimEvidence.verbatim='wrong'),holds)));
check(()=>assert.equal(projectCandidate(r,a,new Set([r.family])).reason,'EXISTING_SOURCE_HOLD'));
check(()=>assert.equal(projectCandidate(r,mutate(c=>c.businessFocus.compatibleFocus='unknown'),holds).reason,'UNKNOWN_INTENT'));
check(()=>assert.equal(projectCandidate(r,mutate(c=>c.businessFocus.requestedItems=[]),holds).reason,'REQUEST_SCOPE_DISAGREEMENT'));
check(()=>assert.equal(projectCandidate(r,mutate(c=>c.roleBindings.contradictionDetected=true),holds).reason,'ROLE_CONFLICT'));
assert.equal(rows.length,1200);
const out={schema:'dh-r55-contextual-projection-research/v1',status:'TECHNICAL_CANDIDATE_PROJECTION_NOT_QUALIFIED',counts,reasons,focuses,claims,controls,rowsDigest:digest(rows),rows:rows.map(({caseId,family,sourceTaskDigest,candidateDigest,status,reason,proposal,claims,planDigest})=>({caseId,family,sourceTaskDigest,candidateDigest,status,reason,proposal,claims,planDigest})),dispatchAllowed:false,fitAuthorized:false,admitted:0,modelCalls:0,fitUpdates:0,limits:'Post-hoc author candidate contract translation; no semantic qualification, no actual native dispatch, no source modification, no new runtime API. Context retained in bound object and original candidate hash; existing holds preserved.'};
console.log(JSON.stringify(out,null,2));
