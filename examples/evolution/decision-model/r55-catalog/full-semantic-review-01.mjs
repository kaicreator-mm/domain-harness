import fs from 'node:fs';import assert from 'node:assert/strict';
import {digest} from '../r52-dm2-compact/compact.mjs';
import {inspectCandidates,requireCandidatePurpose} from './candidate-admission.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url))),write=(n,v)=>fs.writeFileSync(new URL(n,import.meta.url),JSON.stringify(v,null,2)+'\n');
const plan=read('family-plan.json'),old=read('semantic-review-hold-04.json'),risk=read('pilot-04-risk-register.json');
const batches=[['pilot-01-inputs.json','pilot-01-candidate-references.json'],['pilot-02-cal-inputs.json','pilot-02-cal-references.json'],['pilot-02-dev-inputs.json','pilot-02-dev-references.json'],['pilot-03-train-inputs.json','pilot-03-train-references.json'],['pilot-04-inputs.json','pilot-04-references.json']];
const rows=batches.flatMap(([n])=>read(n)),refs=batches.flatMap(([,n])=>read(n)),rm=new Map(refs.map(r=>[r.id,r])),fm=new Map();
for(const r of rows){if(!fm.has(r.family))fm.set(r.family,[]);fm.get(r.family).push(r)}
assert.equal(fm.size,225);assert.equal(rm.size,450);
const prior=inspectCandidates(plan,rows,old),known=new Set(prior.excludedIds);
const roles={mandatoryDependency:{train:['A','B'],cal:['B','A'],dev:['B','A']},conditionalReimbursement:{train:['B','A'],cal:['A','B'],dev:['B','A']},priorClearance:{train:['A','B'],cal:['B','A'],dev:['A','B']}};
const clarify={'train-0011':'SPEND_VS_RESERVE','train-0012':'MANDATORY_VS_RESERVE','cal-0011':'SPEND_VS_QUANTITY','cal-0012':'OVER_CAP_VS_COMMITMENT','dev-0011':'SPEND_VS_RESERVE','dev-0012':'MANDATORY_VS_RESERVE','dev-0031':'SPEND_VS_RESERVE','dev-0032':'MANDATORY_VS_FEASIBILITY','train-0031':'MANDATORY_VS_SPEND','train-0032':'QUANTITY_VS_RESERVE'};
const entries=[];
for(const [id,pair] of fm){
 const a=pair[0],rr=pair.map(x=>rm.get(x.id)),r=rr[0],idx=Number(id.slice(-4)),str=a.stratum,split=a.split;
 assert.equal(pair.length,2);assert(rr.every(x=>x.family===id));assert.deepEqual(pair.map(x=>x.hostWorld),['low','high']);
 const role=Object.hasOwn(r,'contextRole')?r.contextRole:roles[str]?.[split]?.[idx%2?0:1]??null;
 const goal=str==='clarifyCriterion'?(clarify[id.slice('r55-cat-'.length)]??'SPEND_VS_RESERVE'):str;
 const topology=rr.map(x=>({shape:Object.entries(x.expectedFacts).map(([k,v])=>[k,v.status==='REJECT'?'REJECT':v.remainingCents===0?'EXACT':'BELOW']),comparison:str==='increment'?(x.expectedDerived.differenceCents==null?'UNAVAILABLE':Math.sign(x.expectedDerived.differenceCents)):str==='largerRemaining'?(x.expectedDerived.largerRemaining??'UNAVAILABLE'):str==='budgetBoundary'?(x.expectedDerived.boundary??'UNAVAILABLE'):null}));
 entries.push({family:id,split,language:a.language,goal,role,topology,taskDigest:digest(a.task),requestDigest:digest(a.task.requests),question:a.task.question,mechanismKey:digest([goal,role]),topologyKey:digest([goal,role,topology]),previouslyHeld:known.has(a.id),referenceDigest:digest(rr)});
}
const grouped=key=>{const m=new Map();for(const r of entries){const k=r[key];if(!m.has(k))m.set(k,[]);m.get(k).push(r)}return [...m.values()]};
const cross=key=>grouped(key).filter(g=>new Set(g.map(x=>x.split)).size>1);
const dispositions=[];
for(const g of grouped('taskDigest').filter(g=>g.length>1)){
 assert(g.every(x=>x.split==='train'),'EXACT_TASK_CROSS_SPLIT_REQUIRES_NEW_POLICY');
 const [keep,...dups]=g.slice().sort((a,b)=>a.family.localeCompare(b.family));
 for(const d of dups){assert(known.has(d.family+'-low'));dispositions.push({families:[d.family,keep.family],disposition:'QUARANTINE_EXACT_TASK_DUPLICATE',reason:'Identical complete typed task, same two native fixture worlds; later family is not independent evidence.',quarantined:[d.family+'-low',d.family+'-high']})}
}
for(const g of cross('requestDigest')){
 const ids=g.map(x=>x.family).sort(),key=ids.join('|');
 if(key===['r55-cat-dev-0016','r55-cat-train-0008'].join('|'))dispositions.push({families:ids,disposition:'RETAIN_CROSS_GOAL_CONTRAST_CANDIDATE',reason:'Separate feasibility versus mandatory dependency; same typed request intentionally reveals distinct objective, not independent source.'});
 else if(key===['r55-cat-cal-0009','r55-cat-dev-0030'].join('|'))dispositions.push({families:ids,disposition:'KEEP_CONFIRMED_CAL_QUARANTINE',reason:'Same typed request and hard-cap equality criterion across languages; preserve prior disposition.',quarantined:['r55-cat-cal-0009-low','r55-cat-cal-0009-high']});
 else if(key===['r55-cat-dev-0010','r55-cat-train-0021'].join('|'))dispositions.push({families:ids,disposition:'RETAIN_CROSS_GOAL_CONTRAST_CANDIDATE_HELD',reason:'Boundary classification versus remaining amount; distinct output objectives, but shared source and parameters. Existing training hold remains.'});
 else throw Error('UNREVIEWED_EXACT_REQUEST_GROUP '+key);
}
assert.equal(dispositions.filter(d=>d.disposition==='QUARANTINE_EXACT_TASK_DUPLICATE').length,4);assert.equal(dispositions.length,7);
const overlay={...old,status:'EXACT_COLLISIONS_ADJUDICATED_SHARED_MECHANISM_REVIEW_PENDING',decisions:[...old.decisions,...dispositions],parentHead:'7db026510bd882c7a3009a7ca7935f4042645ede',claimComment:7530676922};
const after=inspectCandidates(plan,rows,overlay);assert.deepEqual(after,prior);for(const p of ['SEAL','FIT','SCORE','DISPATCH'])assert.throws(()=>requireCandidatePurpose(p));requireCandidatePurpose('INSPECT_CANDIDATE');
const confirmed=new Set(overlay.decisions.filter(d=>['QUARANTINE_CAL_CANDIDATE_BEFORE_SEAL','QUARANTINE_EXACT_TASK_DUPLICATE','KEEP_CONFIRMED_CAL_QUARANTINE'].includes(d.disposition)).flatMap(d=>d.quarantined??[]));
assert.equal(confirmed.size,10);assert([...confirmed].every(id=>known.has(id)));
const compact=g=>g.map(x=>({family:x.family,split:x.split,language:x.language,previouslyHeld:x.previouslyHeld}));
const report={schema:'dh-r55-catalog-full-semantic-review/v1',status:'EXACT_COLLISION_ADJUDICATION_COMPLETE_MECHANISM_REVIEW_PENDING',families:225,cases:450,confirmedQuarantine:confirmed.size,temporaryHold:after.excludedIds.length-confirmed.size,inspection:after,dispositions,crossGoalGroups:cross('mechanismKey').map(compact),crossGoalRoleTopologyGroups:cross('topologyKey').map(compact),entries,limits:'Canonical goal and role derive from frozen task taxonomy and implementer references, manually reviewed existing role/criterion mappings. Shared goal/role/topology is risk, not proof of leakage; no release solely from absence of exact collision. No split seal or model admission. Same reference authorship; independent semantic assessor still missing.',modelCalls:0,devScored:0,heldout:'NOT_READ'};
write('semantic-review-hold-05.json',overlay);write('full-semantic-review-01.json',report);
console.log(JSON.stringify({families:225,exactDuplicateDispositions:4,exactCrossRequestDispositions:3,confirmed:confirmed.size,temporary:report.temporaryHold,sharedMechanismGroups:report.crossGoalGroups.length,sharedTopologyGroups:report.crossGoalRoleTopologyGroups.length,held:after.excludedIds.length,dev64:after.dev64.length}));
