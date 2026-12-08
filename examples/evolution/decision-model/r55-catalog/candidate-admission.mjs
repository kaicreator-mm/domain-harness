// Candidate inspection only. No caller-supplied boolean grants evaluation or fit.
import assert from 'node:assert/strict';
import {validateTask,digest} from '../r52-dm2-compact/compact.mjs';
export function inspectCandidates(plan,inputs,adjudication){
 assert.equal(plan.schema,'dh-r55-catalog-family-plan/v1');
 assert.equal(adjudication.schema,'dh-r55-catalog-semantic-adjudication/v1');
 const splits=['train','cal','dev'];
 const slots=new Map(splits.flatMap(split=>plan.splits[split].families.map(f=>[f.id,{...f,split}])));
 const quarantined=new Set(adjudication.decisions.flatMap(d=>d.quarantined??[]));
 const families=new Map(),ids=new Set();
 for(const row of inputs){
  const f=slots.get(row.family);
  assert(f&&row.scopeId===plan.scopeId&&row.split===f.split&&row.stratum===f.stratum&&row.language===f.language&&row.lineage===f.lineage,'SLOT_BINDING');
  assert(f.variants.includes(row.hostWorld)&&row.id===f.id+'-'+row.hostWorld&&!ids.has(row.id),'CASE_ID');
  validateTask(row.task);assert.equal(row.task.language,row.language,'TASK_LANGUAGE');
  ids.add(row.id);if(!families.has(f.id))families.set(f.id,[]);families.get(f.id).push(row);
 }
 for(const id of quarantined)assert(ids.has(id),'UNKNOWN_QUARANTINE');
 const candidate=[],excluded=[];
 for(const [id,rows] of families){
  assert(rows.length===2&&new Set(rows.map(r=>r.hostWorld)).size===2&&digest(rows[0].task)===digest(rows[1].task),'PAIR_INCOMPLETE_OR_DRIFT');
  (rows.some(r=>quarantined.has(r.id))?excluded:candidate).push(...rows);
 }
 const dev64=plan.splits.dev.tiers['64'].flatMap(id=>slots.get(id).variants.map(w=>id+'-'+w));
 assert(dev64.length===64&&new Set(dev64).size===64,'DEV_SELECTION');
 const ready=new Set(candidate.map(r=>r.id));
 assert(dev64.every(id=>ready.has(id)),'FROZEN_DEV_SELECTION_INCOMPLETE_OR_QUARANTINED');
 return {status:'CANDIDATE_ONLY',candidateIds:candidate.map(r=>r.id),excludedIds:excluded.map(r=>r.id),dev64,counts:Object.fromEntries(splits.map(s=>[s,candidate.filter(r=>r.split===s).length])),sealed:false,scoreAuthorized:false,fitAuthorized:false};
}
export function requireCandidatePurpose(purpose){
 assert.equal(purpose,'INSPECT_CANDIDATE','UNAUTHORIZED_PURPOSE_PENDING_LINEAGE_PROTOCOL_AND_AUTHORITY');
}
