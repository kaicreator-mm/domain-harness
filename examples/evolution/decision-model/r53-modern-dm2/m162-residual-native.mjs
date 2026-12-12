// M162 native language-intent baseline and matched qualitative result projection.
import assert from 'node:assert/strict';
import {bind,observe} from '../r52-dm2-compact/compact.mjs';
import {nativeProposal,loadTechnicalRows} from '../r52-dm2-compact/research_routes.mjs';
export function selectNative(task,train){
 const q=task.question.normalize('NFKC').toLowerCase();
 const ask={action:'ASK',focus:'clarifyCriterion',requestIds:[]};
 const conflict=/disagree|conflict|未明确|尚未确定|意见不一致/.test(q)&&/priority|criterion|优先|标准/.test(q);
 if(conflict)return {proposal:ask,origin:'NATIVE_AMBIGUITY_RULE'};
 const second=/only (?:the )?(?:second|latter)|只看(?:后|第[二2])|仅(?:第二|后一)/.test(q);
 const first=/only (?:the )?(?:first|former)|只看(?:前|第[一1])|仅(?:第一|前一)/.test(q);
 const ids=first&&!second?['A']:second&&!first?['B']:['A','B'];
 let focus=null;
 if(ids.length===1&&/remaining|leftover|balance|留.*经费|余额|剩余/.test(q))focus='remaining';
 else if(ids.length===2&&/incremental|difference in (?:spend|cost)|额外支出|支出.*变化|增加.*支出/.test(q))focus='increment';
 else if(ids.length===2&&/greater (?:remaining|headroom)|larger (?:remaining|reserve)|more (?:room|headroom)|余额更|更多.*余额|剩余.*更多/.test(q))focus='largerRemaining';
 else if(/feasib|within.*(?:budget|allowance)|预算内|可行/.test(q))focus='feasibility';
 if(focus){const p={action:'PROPOSE',focus,requestIds:ids};bind(task,p);return {proposal:p,origin:'NATIVE_EXPLICIT_RULE'}}
 const result=nativeProposal(train,task);return {proposal:result.proposal,origin:'FROZEN_TRAIN_NEAREST_NEIGHBOR',detail:result};
}
export function resultView(task,proposal,receipts){
 const {input,links}=observe(task,proposal,receipts);
 const ledger=Object.entries(input.observedQuoteFacts).map(([id,f])=>({id,previewStatus:f.status==='COMPLETE'?'ELIGIBLE_PREVIEW':'REJECTED_PREVIEW',commitment:'NOT_ESTABLISHED_BY_PREVIEW',...(f.status==='COMPLETE'?{totalCents:f.totalCents,remainingCents:f.remainingCents}:{reasonCode:f.reasonCode}),source:links[id]}));
 const eligible=ledger.filter(x=>x.previewStatus==='ELIGIBLE_PREVIEW');let comparison={kind:'NOT_APPLICABLE'};
 if(proposal.focus==='largerRemaining'){comparison={kind:'REMAINING_CAPACITY',preferred:eligible.length===0?'NONE':eligible.length===1?eligible[0].id:eligible[0].remainingCents===eligible[1].remainingCents?'TIE':eligible.reduce((a,b)=>a.remainingCents>b.remainingCents?a:b).id}}
 if(proposal.focus==='increment'){const a=eligible.find(x=>x.id==='A'),b=eligible.find(x=>x.id==='B');comparison=a&&b?{kind:'OUTLAY_CHANGE',direction:b.totalCents>a.totalCents?'B_MORE_SPEND':b.totalCents<a.totalCents?'B_LESS_SPEND':'EQUAL_SPEND',deltaCents:b.totalCents-a.totalCents}:{kind:'OUTLAY_CHANGE',direction:'UNKNOWN'}}
 const evidence={quotes:ledger.map(({id,previewStatus,commitment,reasonCode})=>({id,previewStatus,commitment,...(reasonCode?{reasonCode}:{})})),comparison:Object.fromEntries(Object.entries(comparison).filter(([k])=>k!=='deltaCents')),authority:'READ_ONLY_PREVIEW'};
 return {ledger,comparison,evidence};
}
export function nativeAdvice(task,p,view){
 const zh=task.language==='zh';
 if(p.action==='ASK')return {outcome:'ASK',text:zh?'请确认按较少支出还是较多剩余额度作为比较标准。':'Should the comparison prioritize lower outlay or greater remaining allowance?'};
 const e=view.evidence,c=e.comparison,eligible=e.quotes.filter(x=>x.previewStatus==='ELIGIBLE_PREVIEW');
 if(c.kind==='REMAINING_CAPACITY')return {outcome:c.preferred,text:zh?'按已核验可行预览的剩余额度选择；拒绝项不作金额推断，提交评审而非下单。':'Prefer the eligible quote with the greater verified reserve; do not infer an amount for a rejected quote or place an order.'};
 if(c.kind==='OUTLAY_CHANGE')return {outcome:c.direction,text:zh?(c.direction==='UNKNOWN'?'至少一种预览拒绝，无法确定支出变化；请先修订并核验。':'以原生账本的支出差额作为评审依据，不视作采购承诺。'):(c.direction==='UNKNOWN'?'The outlay change cannot be verified; revise the rejected preview.':'Use the verified outlay change for review only.')};
 return {outcome:eligible.length===1?eligible[0].id:eligible.length===0?'NONE':'BOTH',text:zh?'依据已核验的预览及原生账本剩余额度进行规划；拒绝项无可核实金额，不能视为已采购。':'Use the verified eligible preview and remaining allowance for planning; rejected previews have no verified amount and no purchase is authorized.'};
}
export {loadTechnicalRows};
