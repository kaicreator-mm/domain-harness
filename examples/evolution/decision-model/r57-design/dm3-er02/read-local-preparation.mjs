import {createHash} from 'node:crypto';
import {activeBlob} from '../read-research.mjs';
import {validateLocalPreparation} from './local-scope-register.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const blob=b=>createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex');
const deny=reason=>({status:'HOLD',reason,authority:'NONE',dispatch:false,qualification:false});
export function readLocalPreparation(dagBytes,regBytes,receiptBytes,request){
 try{
  if(!Buffer.isBuffer(dagBytes)||blob(dagBytes)!==activeBlob)return deny('CANONICAL_PIN');
  const d=JSON.parse(dagBytes),o=d.r5_7IndependentRoleProgress?.localScopePreparation;
  if(o?.status!=='ADDITIVE_LOCAL_PREPARATION_ONLY'||o.dispatch!==false||o.qualification!==false||o.productionAuthorized!==false)return deny('OVERLAY_NOT_READY');
  if(d.nodes.find(n=>n.id==='ER01')?.status!=='COMPLETE_SCOPED_PUBLIC_RESEARCH_ONLY'||d.nodes.find(n=>n.id==='ER02')?.status!=='PENDING_DEPENDENCIES')return deny('PREDECESSOR_OR_AGGREGATE');
  if(!Buffer.isBuffer(regBytes)||sha(regBytes)!==o.registrySha256||!Buffer.isBuffer(receiptBytes)||sha(receiptBytes)!==o.predecessor.receiptSha256)return deny('EVIDENCE_PIN');
  const receipt=JSON.parse(receiptBytes),reg=JSON.parse(regBytes);
  if(receipt.status!=='COMPLETE_SCOPED_PUBLIC_RESEARCH_ONLY'||receipt.independentReview?.comment!==o.predecessor.reviewComment||receipt.dispatch!==false||receipt.qualification!==false||receipt.productionAuthorized!==false)return deny('PREDECESSOR_RECEIPT');
  const x=o.scopes.find(x=>x.scopeId===request?.scopeId),s=reg.scopes.find(s=>s.scopeId===request?.scopeId);
  if(!s||!x||x.contractDigest!==s.contractDigest||x.versionRequired!==false||x.need!==s.contract.need)return deny('SCOPE_MEMBERSHIP');
  if(request.blockedOperation!==false||request.deniedOperationOverlap!==false)return deny('HISTORICAL_OR_UNKNOWN_HOLD');
  return {...validateLocalPreparation(s,request),authority:'NONE'};
 }catch{return deny('INVALID_EVIDENCE')}
}
