import {createHash,randomUUID} from 'node:crypto';
import {isDeepStrictEqual} from 'node:util';
import {HttpElement,StandardWorkflowSession} from '@kaicreator/domain-harness';
export const contract='catalog.remote-quote/v1';
export const revision='isbn13-2026-11-24';
export const isbn='9780306406157';
const hex=v=>typeof v==='string'&&/^[a-f0-9]{64}$/u.test(v);
const uuid=v=>typeof v==='string'&&/^[a-f0-9-]{36}$/u.test(v);
const integer=(v,min,max)=>Number.isSafeInteger(v)&&v>=min&&v<=max;
const record=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const exact=(v,keys)=>record(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
export const digest=v=>createHash('sha256').update(JSON.stringify(v)).digest('hex');
const stop=(status,code)=>({status,reason:{code,message:code}});
const ok=value=>({status:'COMPLETE',value});
export function validRequest(r,pin){
  return exact(r,['contract','assetRevision','packagePin','correlation','parentRun','parentScope','input'])&&
    r.contract===contract&&r.assetRevision===revision&&r.packagePin===pin&&hex(pin)&&uuid(r.correlation)&&uuid(r.parentRun)&&uuid(r.parentScope)&&
    exact(r.input,['isbn','quantity','budgetCents','priceRevision'])&&r.input.isbn===isbn&&integer(r.input.quantity,1,100)&&integer(r.input.budgetCents,0,1000000)&&r.input.priceRevision==='price-v1';
}
export function validateResponse(r,q,expectedHost,currentPrice){
  if(!exact(r,['contract','assetRevision','packagePin','correlation','parentRun','parentScope','input','remoteHost','remoteRun','remoteScope','result','validationRef'])||
    r.contract!==q.contract||r.assetRevision!==q.assetRevision||r.packagePin!==q.packagePin||r.correlation!==q.correlation||
    r.parentRun!==q.parentRun||r.parentScope!==q.parentScope||!isDeepStrictEqual(r.input,q.input)||r.remoteHost!==expectedHost||
    !uuid(r.remoteRun)||!uuid(r.remoteScope)||r.remoteRun===q.parentRun||
    !exact(r.result,['isbn','quantity','priceCents','totalCents','priceRevision'])||
    r.result.isbn!==q.input.isbn||r.result.quantity!==q.input.quantity||r.result.priceRevision!==q.input.priceRevision||
    !integer(currentPrice,0,1000000)||r.result.priceCents!==currentPrice||
    r.result.totalCents!==currentPrice*q.input.quantity||r.result.totalCents>q.input.budgetCents||
    r.validationRef!==digest([r.remoteRun,r.remoteScope,r.input,r.result]))return stop('UNKNOWN','REMOTE_RESULT_UNPROVEN');
  return ok(r);
}
/** Parent owns the current facts and verifies the actual returned remote result. No resend. */
export async function runRemoteQuote({url,token,pin,expectedHost,input,readCurrent,onRequest,onResponse}){
  const http=new HttpElement({requestBytes:4096,responseBytes:8192,timeoutMs:4000,allowTrustedHttp:true});
  return new StandardWorkflowSession({maxCalls:3,maxSteps:6,maxDepth:1}).run(root=>root.child(0,child=>child.invokeOutcome(async()=>{
    const q={contract,assetRevision:revision,packagePin:pin,correlation:randomUUID(),parentRun:root.runId,parentScope:child.scopeId,input};
    if(!validRequest(q,pin))return stop('REJECT','REMOTE_REQUEST_INVALID');
    onRequest?.(q);
    try{
      const response=await http.request({url,method:'POST',headers:{authorization:'Bearer '+token,'content-type':'application/json'},body:JSON.stringify(q)},child.signal);
      if(response.status===403||response.status===400)return stop('REJECT','REMOTE_REQUEST_DENIED');
      if(response.status!==200)return stop('UNKNOWN','REMOTE_OUTCOME_UNPROVEN');
      const raw=JSON.parse(response.body);
      onResponse?.(raw);
      return validateResponse(raw,q,expectedHost,readCurrent());
    }catch{return stop('UNKNOWN','REMOTE_TRANSPORT_UNPROVEN');}
  })));
}
