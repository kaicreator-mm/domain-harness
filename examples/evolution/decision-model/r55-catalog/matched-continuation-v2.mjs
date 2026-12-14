import assert from 'node:assert/strict';
import {project,observe,digest} from '../r52-dm2-compact/compact.mjs';
import {plan,consume} from '../r53-modern-dm2/tm01_bridge.mjs';
const exact=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).sort().join('|')===keys.slice().sort().join('|');
export function encodeProposal(task,arm){
 const p=project(task);assert(['D1','D2'].includes(arm));
 if(arm==='D1')return p;
 return {stage:p.stage,context:{language:p.language,question:p.question,requestIds:p.requestIds},options:{focus:p.focusOptions,action:p.actionOptions}};
}
export function decodeProposal(p,arm){
 if(arm==='D1'){assert(exact(p,['stage','language','question','requestIds','focusOptions','actionOptions']));return structuredClone(p)}
 assert(arm==='D2'&&exact(p,['stage','context','options'])&&exact(p.context,['language','question','requestIds'])&&exact(p.options,['focus','action']));
 return {stage:p.stage,language:p.context.language,question:p.context.question,requestIds:p.context.requestIds,focusOptions:p.options.focus,actionOptions:p.options.action};
}
export function compileProposal(task,proposal){
 const ids=project(task).requestIds;const checked=plan(task,proposal,ids);
 const canonical={...proposal,requestIds:ids.filter(id=>proposal.requestIds.includes(id))};
 return plan(task,canonical,ids);
}
export function encodeAdvice(task,prepared,host,arm){
 assert(['D1','D2'].includes(arm));
 const checked=consume(task,prepared,host,project(task).requestIds);
 if(checked.kind==='ASK')return null;
 const p=observe(task,prepared.proposal,host.receipts).input;
 if(arm==='D1')return p;
 return {stage:p.stage,context:{language:p.language,question:p.question,focus:p.focus},observations:Object.entries(p.observedQuoteFacts).map(([requestId,facts])=>({requestId,facts}))};
}
export function decodeAdvice(p,arm){
 if(arm==='D1'){assert(exact(p,['stage','language','question','focus','observedQuoteFacts']));return structuredClone(p)}
 assert(arm==='D2'&&exact(p,['stage','context','observations'])&&exact(p.context,['language','question','focus'])&&Array.isArray(p.observations));
 const facts={};for(const e of p.observations){assert(exact(e,['requestId','facts'])&&!Object.hasOwn(facts,e.requestId),'DUPLICATE_OBSERVATION');Object.defineProperty(facts,e.requestId,{value:e.facts,enumerable:true});}
 return {stage:p.stage,language:p.context.language,question:p.context.question,focus:p.context.focus,observedQuoteFacts:facts};
}
const uniqueSorted=(xs,key=x=>x)=>{assert(Array.isArray(xs));assert.equal(new Set(xs.map(key)).size,xs.length,'DUPLICATE_SET_MEMBER');return [...xs].sort((a,b)=>key(a).localeCompare(key(b)))};
export function compileArtifact(task,prepared,host,draft){
 const checked=consume(task,prepared,host,project(task).requestIds);
 const fixed={authority:'NONE',publication:'DRAFT_ONLY'};
 if(checked.kind==='ASK'){assert(draft===null,'ASK_NO_SECOND_TURN');return {kind:'ASK',question:task.language==='zh'?'请确认本次采用哪个决策标准？':'Which decision criterion should be used?',...fixed}}
 assert(exact(draft,['kind','claims','derived','next'])&&draft.kind==='ADVISE'&&Array.isArray(draft.claims),'DRAFT_SCHEMA');
 const evidence=checked.evidence,ids=evidence.map(e=>e.requestId),f=Object.fromEntries(evidence.map(e=>[e.requestId,e.facts]));
 const claims=new Map();for(const c of draft.claims){assert(exact(c,['requestId','facts'])&&ids.includes(c.requestId)&&!claims.has(c.requestId),'CLAIM_BINDING');assert.deepEqual(c.facts,f[c.requestId],'FACT_MISMATCH');claims.set(c.requestId,c.facts)}
 assert.equal(claims.size,ids.length,'MISSING_CLAIMS');
 const eligible=ids.filter(id=>f[id].status==='COMPLETE'),rejected=ids.filter(id=>f[id].status==='REJECT'),derived={eligible,rejected},focus=prepared.proposal.focus,both=ids.length===2&&eligible.length===2;
 if(focus==='remaining'){assert.equal(ids.length,1);derived.remainingCents=f[ids[0]].remainingCents??null}
 if(focus==='increment'){assert.equal(ids.length,2);derived.differenceCents=both?f[ids[0]].totalCents-f[ids[1]].totalCents:null}
 if(focus==='largerRemaining'){assert.equal(ids.length,2);derived.largerRemaining=both?(f[ids[0]].remainingCents===f[ids[1]].remainingCents?'TIE':f[ids[0]].remainingCents>f[ids[1]].remainingCents?ids[0]:ids[1]):null}
 if(focus==='budgetBoundary'&&ids.length===1)derived.boundary=rejected.length?'OVER_CAP':f[ids[0]].remainingCents===0?'EXACT_CAP':'BELOW_CAP';
 assert(exact(draft.derived,Object.keys(derived)),'DERIVED_SCHEMA');assert.deepEqual({...draft.derived,eligible:uniqueSorted(draft.derived.eligible),rejected:uniqueSorted(draft.derived.rejected)},{...derived,eligible:uniqueSorted(derived.eligible),rejected:uniqueSorted(derived.rejected)},'DERIVED_MISMATCH');
 assert(Array.isArray(draft.next)&&draft.next.length<=3,'NEXT_SCHEMA');
 const revise=rejected.map(id=>({kind:'REVISE_CONSTRAINTS',id}));
 uniqueSorted(draft.next,digest);assert.deepEqual(uniqueSorted(draft.next.filter(x=>x.kind==='REVISE_CONSTRAINTS'),digest),uniqueSorted(revise,digest),'REJECTION_HANDOFF');
 const extra=draft.next.filter(x=>x.kind!=='REVISE_CONSTRAINTS');assert(extra.length<=1,'CONTEXT_ACTION_LIMIT');
 for(const a of extra){
  if(a.kind==='NO_TRANSFER_BETWEEN_PREVIEWS'){assert(exact(a,['kind'])&&ids.length===2&&focus==='feasibility','CONTEXT_ACTION');continue}
  assert(exact(a,['kind','id'])&&ids.includes(a.id),'CONTEXT_BINDING');
  const valid=(focus==='feasibility'&&a.kind===(eligible.includes(a.id)?'MANDATORY_QUOTE_ELIGIBLE_NOT_READY':'MANDATORY_UNRESOLVED_NO_SUBSTITUTION'))||(focus==='budgetBoundary'&&['VERIFY_WRITTEN_REIMBURSEMENT_NOT_COMMITTED','VERIFY_CURRENT_AUTHORIZATION_NOT_GRANTED'].includes(a.kind));
  assert(valid,'CONTEXT_ACTION');
 }
 // Contextual correctness and completeness are evaluated separately against reference; no publish authority.
 return {kind:'ADVISE',focus,evidence,derived,next:structuredClone([...revise,...extra]),...fixed};
}
