import {createHash} from 'node:crypto';
// Exact canonical pin. A subsequent legitimate state transition must update this pin with its tests.
const pin='c7d6c80e62df2df76bfdb5fcfabc58b6c37515de';
export const activeBlob=pin;
const blocked=reason=>({status:'HOLD',reason,authority:'NONE',dispatch:false,qualification:false,adopt:false});
const hash=b=>createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex');
export function readR57Research(bytes,{purpose,node,blockedOperation,deniedOperationOverlap}={}){
 if(!Buffer.isBuffer(bytes)||hash(bytes)!==pin)return blocked('STALE_OR_UNKNOWN_CANONICAL');
 let d;try{d=JSON.parse(bytes)}catch{return blocked('INVALID_CANONICAL')}
 const r=d.r5_7DM2;
 if(d.status!=='ACTIVE_R5_7'||r?.status!=='ACTIVE_OWNER_CONFIRMED_SCOPED_R5_7'||r.dispatch!==false||r.review?.candidateBlob!=='581b90156c0b04ec30ebd93d6d91b9cf31784efb')return blocked('UNVERIFIED_R57');
 if(purpose!=='RESEARCH_PROGRESS')return blocked('NO_PRODUCTION_OR_EXECUTION_AUTHORITY');
 if(blockedOperation!==false||deniedOperationOverlap!==false)return blocked('HISTORICAL_OR_UNKNOWN_HOLD');
 const n=d.nodes.find(n=>n.id===node);
 if(!n||n.role!=='DM2')return blocked('UNKNOWN_OR_UNRELATED_NODE');
 const s=n.r5_7ResearchClosure;
 if(s?.authority==='RESEARCH_ONLY'&&['LR04B','LR05'].includes(node)&&s.status.startsWith('COMPLETE_SCOPED_R57_'))return {status:'RESEARCH_COMPARISON_COMPLETE',node,authority:'NONE',dispatch:false,qualification:false,adopt:false,productionStatus:s.productionStatus};
 if(node==='M03-LA')return {status:'TERMINAL_NEGATIVE_NOT_QUALITY',node,authority:'NONE',dispatch:false,qualification:false,adopt:false};
 if(s?.authority==='RESEARCH_ONLY')return {status:'RESEARCH_PENDING',node,authority:'NONE',dispatch:false,qualification:false,adopt:false};
 return blocked('NO_NEW_R57_DISPOSITION');
}
