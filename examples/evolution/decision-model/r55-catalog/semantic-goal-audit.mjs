import fs from 'node:fs';
import assert from 'node:assert/strict';
import {digest} from '../r52-dm2-compact/compact.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const inputs=['pilot-01-inputs.json','pilot-02-cal-inputs.json','pilot-02-dev-inputs.json'].flatMap(read);
const refs=['pilot-01-candidate-references.json','pilot-02-cal-references.json','pilot-02-dev-references.json'].flatMap(read);
const rm=new Map(refs.map(r=>[r.id,r]));
const fm=new Map();
for(const r of inputs){if(!fm.has(r.family))fm.set(r.family,[]);fm.get(r.family).push(r)}
assert.equal(fm.size,77);assert.equal(rm.size,154);
const entries=[];
const roles={mandatoryDependency:{train:['A','B'],cal:['B','A'],dev:['B','A']},conditionalReimbursement:{train:['B','A'],cal:['A','B'],dev:['B','A']},priorClearance:{train:['A','B'],cal:['B','A'],dev:['A','B']}};
const clarify={'train-0011':'SPEND_VS_RESERVE','train-0012':'MANDATORY_VS_RESERVE','cal-0011':'SPEND_VS_QUANTITY','cal-0012':'OVER_CAP_VS_COMMITMENT','dev-0011':'SPEND_VS_RESERVE','dev-0012':'MANDATORY_VS_RESERVE','dev-0031':'SPEND_VS_RESERVE','dev-0032':'MANDATORY_VS_FEASIBILITY'};
for(const [id,rs] of fm){
 assert.equal(rs.length,2);assert.deepEqual(rs.map(x=>x.hostWorld),['low','high']);
 const a=rs[0],rr=rs.map(r=>rm.get(r.id));assert(rr.every(r=>r?.family===id));
 const str=a.stratum,idx=Number(id.slice(-4)),role=roles[str]?.[a.split]?.[idx%2?0:1]??(str==='restrictedLedger'?'A':null);
 const goal=str==='clarifyCriterion'?clarify[id.slice('r55-cat-'.length)]:str;
 assert(goal,'UNKNOWN_GOAL');
 const derived=rr.map(r=>{
  const d=r.expectedDerived,f=r.expectedFacts;
  const shape=Object.entries(f).map(([k,v])=>[k,v.status==='REJECT'?'REJECT':v.remainingCents===0?'EXACT':'BELOW']);
  return {shape,comparison:str==='increment'?(d.differenceCents==null?'UNAVAILABLE':Math.sign(d.differenceCents)):str==='largerRemaining'?(d.largerRemaining??'UNAVAILABLE'):str==='budgetBoundary'?(d.boundary??'UNKNOWN'):null};
 });
 entries.push({id,split:a.split,language:a.language,goal,role,derived,referenceClauses:[...new Set(rr.flatMap(r=>r.semanticClauses))],requestSignature:digest(a.task.requests),semanticSignature:JSON.stringify([goal,role,derived]),disposition:id==='r55-cat-cal-0009'?'QUARANTINE_CONFIRMED':'CANDIDATE_UNSEALED'});
}
const groups=key=>{const m=new Map();for(const r of entries){const k=r[key];if(!m.has(k))m.set(k,[]);m.get(k).push(r)}return [...m.values()].filter(g=>new Set(g.map(r=>r.split)).size>1).map(g=>({signature:g[0][key],families:g.map(r=>r.id)}))};
const active=entries.filter(x=>x.disposition!=='QUARANTINE_CONFIRMED');
const near=groups('semanticSignature');const exact=groups('requestSignature');
const risk=near.filter(g=>g.families.some(id=>id.includes('-dev-'))).flatMap(g=>g.families.filter(id=>!id.includes('-dev-')&&id!=='r55-cat-cal-0009'));
console.log(JSON.stringify({schema:'dh-r55-catalog-semantic-goal-audit/v1',status:'SEMANTIC_SPLIT_SEAL_BLOCKED',families:entries.length,activeAfterKnownQuarantine:active.length,exactRequestGroups:exact,goalRoleOutcomeCrossSplitGroups:near,nonDevReviewCandidates:[...new Set(risk)],entries,interpretation:'Goal and role manually canonicalized from existing visible questions and clauses; signed/ranked outcome abstractions from candidate references, not actual scores. Identical goal/role/outcome is a near-equivalence risk, not proof of leakage; do not count wording/amount changes as independent mechanisms. Preserve dev64 and known quarantine; no automatic new quarantine or replacement. Need richer latent scenario/protocol variety or explicit shared-rule vs held-out mechanism evaluation design before sealing.',devScored:0,modelCalls:0,heldout:'NOT_READ'},null,2));
