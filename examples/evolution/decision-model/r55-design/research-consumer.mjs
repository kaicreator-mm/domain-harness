// Canonical R5.5 research disposition boundary. No execution or adoption authority.
import {researchReadiness,stagedDecision} from './decision-table.mjs';
const deny=reason=>({status:'BLOCKED',reason,authority:'NONE'});
export function readResearchDisposition(dag,consumer,scope,stage){
 const r=dag?.r5_5DM2;
 const s=dag?.r5_6DM2;
 const inheritedR56=dag?.status==='ACTIVE_R5_6'&&s?.status==='ACTIVE_OWNER_CONFIRMED_SCOPED_R5_6'&&s?.review?.candidateBlob==='dbbacca339d63d2e230d1d29d0ab1e85b12197d0'&&s?.freeze?.blob==='4cfcef409ff109387bd6f3e837dee3590f020556'&&s?.r55ReadOnlyCompatibility===true&&s?.dispatch===false;
 // Compatibility is historical research disposition only; R5.6 scheduling and all
 // actual operation gates are separately authoritative. Never grants dispatch.
 if((dag?.status!=='ACTIVE_R5_5'&&!inheritedR56)||r?.status!=='ACTIVE_OWNER_CONFIRMED_SCOPED_R5_5'||r?.review?.candidateBlob!=='fe84afe08ddaab32d111154bc1d5f63979cb97db'||r?.freeze?.blob!=='b97dc5901650d5b94cff48e9f9a0788cecacecb5')return deny('CANONICAL_R55_NOT_ACTIVE');
 if(!r.researchConsumer?.consumers?.includes(consumer)||scope?.scopeClass!=='SYNTHETIC_DOMAIN_RESEARCH')return deny('WRONG_CONSUMER_OR_SCOPE');
 return {status:'RESEARCH_DISPOSITION_ONLY',consumer,disposition:researchReadiness({...scope,active:true,dispatch:false}),evaluation:stage===undefined?null:stagedDecision({...stage,nextBudgetAuthorized:false}),authority:'NONE',dispatch:false,adopt:false,originalAggregate:'UNCHANGED_ORIGINAL_GATES'};
}

// R5.6 candidate planning entry. No actual source read, execution or controller
// authorization: the caller must authenticate every bound receipt independently.
export {readR56PreparationCandidate} from '../r56-design/preparation-entry.mjs';
