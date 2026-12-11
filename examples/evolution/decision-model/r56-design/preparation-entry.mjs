import {createHash} from 'node:crypto';
import {guardedStage} from './preuse-guard.mjs';
const no=reason=>({status:'HOLD',reason,authority:'NONE',dispatch:false,qualification:false});
const sha=b=>createHash('sha256').update(b).digest('hex');
// Exact proposal bytes are bound by the controller before use. This entry does
// not authenticate owner authority, execute operations or clear the active HOLD.
export function readR56PreparationCandidate(request,canonicalBytes,proposalBytes){
 if(!request||!Buffer.isBuffer(proposalBytes))return no('MISSING_PROPOSAL');
 const digest=sha(proposalBytes);
 if(digest!=='31efdf6eda82877ac1235177770529540fc15d36f1f26c911210f3b2fadfc357'||request.proposalSHA256!==digest)return no('PROPOSAL_SCOPE_MISMATCH');
 let p;try{p=JSON.parse(proposalBytes)}catch{return no('INVALID_PROPOSAL')}
 if(!p||typeof p!=='object'||Array.isArray(p))return no('INVALID_PROPOSAL');
 if(p.schema!=='dh-r56-inventory-source-only-operation-proposal/v1'||p.status!=='PROPOSED_NOT_AUTHORIZED_NOT_EXECUTED'||p.dispatch!==false||p.authorization!=='PENDING_EXACT_SCOPE_AND_CONTROLLER_ACCEPTANCE')return no('WRONG_PROPOSAL');
 if(request.focus!==p.focus||request.domain!==p.domain||request.prepMode!==p.mode||request.prepOperation!==p.operation||request.operation!=='PREP')return no('PROPOSAL_SCOPE_MISMATCH');
 if(p.focus!=='catalog'||p.domain!=='inventory-fulfillment'||p.mode!=='SOURCE_ONLY'||p.operation!=='READ_ONLY_SOURCE_LINEAGE')return no('UNSUPPORTED_SCOPE');
 // Proposed ceilings limit this candidate operation, not cumulative authorization.
 for(const [k,cap] of Object.entries(p.proposedCaps)){
  const v=request.ledger?.[k]?.requested;
  if(!Number.isSafeInteger(v)||v<0||v>cap)return no('PROPOSED_OPERATION_CAP');
 }
 // Existing frozen guard remains the only candidate decision path.
 const r=guardedStage(request,canonicalBytes);
 if(r.status!=='PREP_CANDIDATE')return {...r,authority:'NONE'};
 return {status:'PREPARATION_CANDIDATE_ONLY',authority:'NONE',dispatch:false,qualification:false,actualPreparationReady:false,hold:'AUTHENTICATED_SCOPE_LEDGER_CONTROLLER_AND_CI_REQUIRED',proposalSHA256:digest};
}
