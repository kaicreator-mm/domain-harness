import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const stable=x=>Array.isArray(x)?'['+x.map(stable).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+stable(x[k])).join(',')+'}':JSON.stringify(x);
export const digest=x=>createHash('sha256').update(stable(x)).digest('hex');
export function inspect(plan,rows,refs,hostWorlds){
 const slots=new Map(Object.entries(plan.splits).flatMap(([split,v])=>v.families.map(f=>[f.id,{...f,split}])));
 const ids=new Set(),families=new Map(),references=new Map();
 for(const r of refs){assert(!references.has(r.id),'DUPLICATE_REFERENCE');references.set(r.id,r)}
 for(const r of rows){
  const f=slots.get(r.family);assert(f&&r.scopeId===plan.scopeId&&r.split===f.split&&r.stratum===f.stratum&&r.language===f.language&&r.lineage===f.lineage,'FROZEN_SLOT');
  assert(f.variants.some(v=>r.id===f.id+'-'+v)&&!ids.has(r.id),'CASE_ID');
  assert(r.task.language===f.language&&typeof r.task.question==='string'&&r.task.question.trim()&&r.task.request&&typeof r.task.request==='object','TASK');
  assert(!Object.hasOwn(r.task,'expectedStatus')&&!Object.hasOwn(r.task,'expectedCategory')&&!Object.hasOwn(r.task,'hostWorld'),'REFERENCE_IN_TASK');
  if(hostWorlds)assert(Object.hasOwn(hostWorlds,r.id),'HOST_WORLD_BINDING');
  const ref=references.get(r.id);assert(ref&&ref.family===r.family&&ref.authority==='NONE'&&ref.referenceStatus==='IMPLEMENTER_CANDIDATE_NOT_SEALED','REFERENCE_BINDING');
  ids.add(r.id);if(!families.has(f.id))families.set(f.id,[]);families.get(f.id).push(r);
 }
 assert.equal(references.size,ids.size,'REFERENCE_COVERAGE');
 if(hostWorlds)assert.equal(Object.keys(hostWorlds).length,ids.size,'HOST_WORLD_COVERAGE');
 for(const rs of families.values()){assert(rs.length===2,'PAIR_INCOMPLETE');assert.notEqual(digest([rs[0].task,hostWorlds?.[rs[0].id]??null]),digest([rs[1].task,hostWorlds?.[rs[1].id]??null]),'PAIR_NO_CHANGE')}
 const group=key=>{const m=new Map();for(const r of rows){const k=key(r);if(!m.has(k))m.set(k,[]);m.get(k).push(r)}return [...m.values()].filter(rs=>new Set(rs.map(r=>r.split)).size>1).map(rs=>rs.map(r=>r.id))};
 return {status:'CANDIDATE_ONLY',cases:rows.length,families:families.size,splits:Object.fromEntries(['train','cal','dev'].map(s=>[s,rows.filter(r=>r.split===s).length])),crossSplitRequestGroups:group(r=>digest([r.hostScope,r.task.request])),crossSplitQuestionGroups:group(r=>r.task.question.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'')),sealed:false,scoreAuthorized:false,fitAuthorized:false};
}
export function normalize(domain,row,native){
 const result=domain==='repair-quote'?native.outcome:native;
 assert(result&&['COMPLETE','REJECT','ASK','WAIT','UNKNOWN'].includes(result.status),'UNSUPPORTED_OUTCOME');
 const evidence={requestDigest:digest([row.hostScope,row.task.request]),resultDigest:digest(native)};
 const out={caseId:row.id,status:result.status,evidence,authority:'NONE',publication:'DRAFT_ONLY'};
 if(result.status!=='COMPLETE'){assert(result.reason?.code&&!Object.hasOwn(result,'value'),'NONCOMPLETE_VALUE');return {...out,reasonCode:result.reason.code}}
 if(domain==='repair-quote'){
  const v=result.value,r=native.usedRule;assert(v?.approved===true&&r&&r.id===v.ruleId&&v.tenant===row.hostScope&&v.quote===row.task.request.quote&&v.quote<=v.ceiling&&v.ceiling===r.ceiling,'REPAIR_BINDING');
  return {...out,facts:{quote:v.quote,ceiling:v.ceiling,ruleId:v.ruleId,ruleFeasible:true,operationalApproval:'NOT_GRANTED'}};
 }
 assert.equal(domain,'air-quality','DOMAIN');
 const v=result.value;assert(v.station===row.hostScope&&v.day===row.task.request.requestedDay&&v.index===row.task.request.observation.index&&v.evidence.observationSource===row.task.request.observation.source,'AIR_BINDING');
 return {...out,facts:{station:v.station,day:v.day,index:v.index,category:v.category,observationSource:v.evidence.observationSource,rule:v.evidence.rule}};
}
