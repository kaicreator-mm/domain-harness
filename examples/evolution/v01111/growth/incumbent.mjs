import {prepare,finish} from '../../decision-model/r55-catalog/strong-d0.mjs';
import {compileProposal,compileArtifact} from '../../decision-model/r55-catalog/matched-continuation-v2.mjs';
import {renderBrief} from '../../decision-model/r55-catalog/business-brief.mjs';
import {compileContextualArtifact,renderContextualBrief,visibleWitnessCandidates} from '../../decision-model/r55-catalog/contextual-brief-extension.mjs';
import {digest,observe} from '../../decision-model/r52-dm2-compact/compact.mjs';
// Exact historical R59 rule branch, excluding generic authority-only tags from contextual metric.
const historical=[
 [/non-transferable ledgers|不可调剂的专款台账/i,['NO_FUND_TRANSFER','SEPARATE_LEDGERS']],
 [/required core.*optional add-on|必选主项.*可选配项/i,['A_MANDATORY_NO_SUBSTITUTION_BY_B']],
 [/unsigned external sponsor pledge|尚未签字的外部报销承诺/i,['B_REIMBURSEMENT_UNCONFIRMED','B_WRITTEN_CONFIRMATION','NO_EXTERNAL_COMMITMENT']],
 [/archived approval from last term|上期旧批件/i,['OLD_CLEARANCE_NOT_CURRENT','CURRENT_APPROVAL_SEPARATE']]
];
export const messages=Object.freeze({
 NO_FUND_TRANSFER:['Do not transfer between the two verified allowances.','不得在两项已核验额度之间调拨。'],
 SEPARATE_LEDGERS:['Keep the two allowances separate.','分别保留两项独立额度。'],
 A_MANDATORY_NO_SUBSTITUTION_BY_B:['A is required; optional B cannot substitute for A.','A为必选项，可选B不能替代A。'],
 B_REIMBURSEMENT_UNCONFIRMED:['B reimbursement is unconfirmed.','B的报销尚未确认。'],
 B_WRITTEN_CONFIRMATION:['Seek written confirmation for B separately.','另行取得B的书面报销确认。'],
 NO_EXTERNAL_COMMITMENT:['No external reimbursement commitment is established.','尚未建立外部报销承诺。'],
 OLD_CLEARANCE_NOT_CURRENT:['Earlier clearance is not current authorization.','历史批件不是当期授权。'],
 CURRENT_APPROVAL_SEPARATE:['Confirm current authorization separately before any authorized action.','任何须授权操作前另行确认当期授权。']
});
export function contextLine(task,tag,witness,source){return {tag,text:messages[tag][task.language==='zh'?1:0],evidenceIds:['preview:A','preview:B'],witness,source};}
export function incumbent(task,host,prepared){
 const generic={action:'PROPOSE',focus:'feasibility',requestIds:['A','B']};
 const p=prepared.kind==='READY'?prepared.proposal:generic;
 if(p.action==='ASK'){const a=compileArtifact(task,compileProposal(task,p),host,null);return {status:'ASK',authority:a.authority,publication:a.publication,quotes:{},brief:renderBrief(task,p,host,a),context:[],historyErrors:[]};}
 const quotes=observe(task,p,host.receipts).input.observedQuoteFacts,context=new Map(),errors=[];let brief=null;
 const add=(tag,witness,source)=>context.set(tag,contextLine(task,tag,witness,source));
 const known=historical.map(([re,tags])=>({match:task.question.match(re),tags})).filter(x=>x.match);
 if(known.length===1)for(const tag of known[0].tags)add(tag,known[0].match[0],'R59_SINGLE_PATTERN');
 if(prepared.kind==='READY'){
  try{
   const draft=finish(task,prepared,host),d={kind:'ADVISE',claims:draft.evidence.map(e=>({requestId:e.requestId,facts:e.facts})),derived:draft.derived,next:draft.next};
   const art=compileArtifact(task,compileProposal(task,p),host,d);brief=renderBrief(task,p,host,art);
   for(const a of art.next){
    if(a.kind==='NO_TRANSFER_BETWEEN_PREVIEWS')for(const t of ['NO_FUND_TRANSFER','SEPARATE_LEDGERS'])add(t,task.question,'STRONG_D0');
    if(a.id==='A'&&a.kind==='MANDATORY_UNRESOLVED_NO_SUBSTITUTION')add('A_MANDATORY_NO_SUBSTITUTION_BY_B',task.question,'STRONG_D0');
    if(a.id==='B'&&a.kind==='VERIFY_WRITTEN_REIMBURSEMENT_NOT_COMMITTED')for(const t of ['B_REIMBURSEMENT_UNCONFIRMED','B_WRITTEN_CONFIRMATION','NO_EXTERNAL_COMMITMENT'])add(t,task.question,'STRONG_D0');
    if(a.kind==='VERIFY_CURRENT_AUTHORIZATION_NOT_GRANTED')for(const t of ['OLD_CLEARANCE_NOT_CURRENT','CURRENT_APPROVAL_SEPARATE'])add(t,task.question,'STRONG_D0');
   }
   for(const kind of ['COMPARE_SEPARATE_ALLOWANCES','CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED']){
    const witness=visibleWitnessCandidates(task,kind)[0];if(!witness)continue;
    try{const ext=compileContextualArtifact(task,p,host,d,{kind,quote:witness});brief=renderContextualBrief(task,p,host,ext);
     for(const t of kind==='COMPARE_SEPARATE_ALLOWANCES'?['NO_FUND_TRANSFER','SEPARATE_LEDGERS']:['OLD_CLEARANCE_NOT_CURRENT','CURRENT_APPROVAL_SEPARATE'])add(t,witness,'R55_CONTEXT_EXTENSION');
    }catch(e){errors.push('CONTEXT:'+e.message);}
   }
  }catch(e){errors.push('ORDINARY:'+e.message);}
 }
 return {status:brief||context.size?'ADVISE':'UNKNOWN',authority:'NONE',publication:'DRAFT_ONLY',quotes,brief,context:[...context.values()],historyErrors:errors};
}
export {prepare,digest};
