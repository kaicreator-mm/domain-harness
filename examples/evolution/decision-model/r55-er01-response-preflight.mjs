// Offline normalized-envelope research helper. Not a raw provider adapter or dispatcher.
// Caller must independently authenticate and bind raw response, version, request and budget.
const stop=reason=>({status:'STOP',reason,dispatch:false,retry:false,qualification:'NOT_VALIDATED'});
export function inspectResponseEnvelope(envelope,validate){
 if(!envelope||typeof envelope!=='object'||Array.isArray(envelope))return stop('INVALID_ENVELOPE');
 if(envelope.status==='REFUSED')return stop('REFUSED');
 if(envelope.status!=='COMPLETE')return stop('NONCOMPLETE');
 if(typeof envelope.text!=='string'||!envelope.text.trim())return stop('EMPTY_CONTENT');
 let value;
 try{value=JSON.parse(envelope.text)}catch{return stop('INVALID_JSON')}
 if(!value||typeof value!=='object'||Array.isArray(value))return stop('INVALID_OBJECT');
 if(typeof validate!=='function')return stop('NO_LOCAL_VALIDATOR');
 try{if(validate(value)!==true)return stop('LOCAL_VALIDATION_FAILED')}catch{return stop('LOCAL_VALIDATION_FAILED')}
 return {status:'LOCAL_CANDIDATE_ONLY',dispatch:false,retry:false,qualification:'NOT_VALIDATED'};
}
