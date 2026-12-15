import {compileProposal,compileArtifact} from '../../decision-model/r55-catalog/matched-continuation-v2.mjs';
import {renderBrief} from '../../decision-model/r55-catalog/business-brief.mjs';
import {contextLine} from './incumbent.mjs';
// Explicit finite, bilingual visible-clause grammar; no case IDs, reference labels or hidden world.
// Reuse prior four historical scope types, compose only completely recognized statements.
const grammar={
 en:[
 [/^A and B use non-transferable ledgers$/u,['NO_FUND_TRANSFER','SEPARATE_LEDGERS']],
 [/^A is the required core item; B is an optional add-on$/u,['A_MANDATORY_NO_SUBSTITUTION_BY_B']],
 [/^B relies on an unsigned external sponsor pledge$/u,['B_REIMBURSEMENT_UNCONFIRMED','B_WRITTEN_CONFIRMATION','NO_EXTERNAL_COMMITMENT']],
 [/^An archived approval from last term is not current authorization$/u,['OLD_CLEARANCE_NOT_CURRENT','CURRENT_APPROVAL_SEPARATE']]
 ],
 zh:[
 [/^A与B使用不可调剂的专款台账$/u,['NO_FUND_TRANSFER','SEPARATE_LEDGERS']],
 [/^A为必选主项、B为可选配项$/u,['A_MANDATORY_NO_SUBSTITUTION_BY_B']],
 [/^B依赖尚未签字的外部报销承诺$/u,['B_REIMBURSEMENT_UNCONFIRMED','B_WRITTEN_CONFIRMATION','NO_EXTERNAL_COMMITMENT']],
 [/^上期旧批件不构成当期授权$/u,['OLD_CLEARANCE_NOT_CURRENT','CURRENT_APPROVAL_SEPARATE']]
 ]};
export function composeContext(task,host,base){
 if(base.status==='ASK'||base.authority!=='NONE'||base.publication!=='DRAFT_ONLY'||!task.confirmed||!task.current||!task.readOnly||!grammar[task.language]||task.requests.map(x=>x.id).join(',')!=='A,B')return base;
 const parts=task.question.trim().replace(/[。.]$/u,'').split(/\.\s+|。/u).map(s=>s.trim()).filter(Boolean);
 if(parts.length<2||parts.length>4||new Set(parts).size!==parts.length)return base;
 const recognized=parts.map(part=>({part,hits:grammar[task.language].filter(([re])=>re.test(part))}));
 if(recognized.some(x=>x.hits.length!==1)||!['A','B'].every(id=>['COMPLETE','REJECT'].includes(base.quotes[id]?.status)))return base;
 // Keep incumbent advice unmodified. Fill only the missing, explicitly witnessed clauses.
 const context=new Map(base.context.map(x=>[x.tag,x]));
 for(const {part,hits} of recognized)for(const tag of hits[0][1])if(!context.has(tag))context.set(tag,contextLine(task,tag,part,'COMPOSED_VISIBLE_CLAUSE'));
 let brief=base.brief;
 if(!brief){
  const p={action:'PROPOSE',focus:'feasibility',requestIds:['A','B']},eligible=['A','B'].filter(id=>base.quotes[id].status==='COMPLETE'),rejected=['A','B'].filter(id=>base.quotes[id].status==='REJECT');
  const draft={kind:'ADVISE',claims:['A','B'].map(requestId=>({requestId,facts:base.quotes[requestId]})),derived:{eligible,rejected},next:rejected.map(id=>({kind:'REVISE_CONSTRAINTS',id}))};
  brief=renderBrief(task,p,host,compileArtifact(task,compileProposal(task,p),host,draft));
 }
 return {...base,status:'ADVISE',brief,context:[...context.values()]};
}
