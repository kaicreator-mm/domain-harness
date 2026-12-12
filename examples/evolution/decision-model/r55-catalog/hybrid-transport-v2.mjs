// Unknown transport/protocol failures are terminal, not semantic refusals.
export class TechnicalStop extends Error{
 constructor(code,cause){super(code,{cause});this.name='TechnicalStop';this.code=code;}
}
export function stopReason(error,stage){
 if(error instanceof TechnicalStop)return error.code;
 // A compiler or semantic mismatch is only a case-local rejection after a
 // successfully completed host/transport operation; unknown exceptions fail closed.
 if(stage==='ASSESS'&&error?.code==='ERR_ASSERTION')return null;
 return 'TECHNICAL_OR_CONTROLLER_FAILURE:'+stage;
}
export function createTransport({port,reserve,assertWall,strictJSON,timeoutMs=15000}){
 if(!Number.isInteger(port)||port<1024||port>65535)throw new TechnicalStop('PORT');
 let terminal=null;
 return async function post(path,body){
  if(terminal)throw terminal;
  try{
   assertWall();reserve('endpointCalls',1);
   const z=await fetch('http://127.0.0.1:'+port+path,{method:'POST',body:JSON.stringify(body),headers:{'content-type':'application/json'},redirect:'error',signal:AbortSignal.timeout(timeoutMs)});
   if(!z.ok)throw new TechnicalStop('HTTP_'+z.status);
   const text=await z.text();
   if(Buffer.byteLength(text)>2*1024*1024)throw new TechnicalStop('RESPONSE_SIZE');
   try{return strictJSON(text)}catch(e){throw new TechnicalStop('RESPONSE_JSON',e)}
  }catch(e){terminal=e instanceof TechnicalStop?e:new TechnicalStop('TRANSPORT_OR_BUDGET',e);throw terminal}
 }
}
