import {CliElement} from '@kaicreator/domain-harness';
import {contentFingerprint} from '@kaicreator/dh-ext-data';
const stop=(status,code)=>({status,reason:{code,message:code}});
const valid=x=>typeof x==='string'&&x.length>0&&x.length<=256;
/** Trusted host binds a local professional command to one exact role/revision. No model-selected executable or shell. */
export class ExternalEvolutionPort{
 #profile;#cli;
 constructor({role,id,revision,executable,args,timeoutMs=1000,requestBytes=8192,responseBytes=8192}){
  if(!['forge-build','simulator-evaluate','formal-tool'].includes(role)||![id,revision,executable].every(valid)||!Array.isArray(args)||args.length>16||!args.every(valid)||![timeoutMs,requestBytes,responseBytes].every(n=>Number.isSafeInteger(n)&&n>0&&n<=65536))throw Error('EVOLUTION_PORT_PROFILE');
  this.#profile=Object.freeze({role,id,revision,executable,args:Object.freeze([...args]),timeoutMs,requestBytes,responseBytes});this.#cli=new CliElement(timeoutMs,responseBytes);
 }
 async invoke(root,{input,scopeRef,sourceRef},current,decode){
  const p=this.#profile;
  if(!valid(scopeRef)||!valid(sourceRef)||typeof current!=='function'||typeof decode!=='function')return stop('REJECT','EVOLUTION_PORT_REQUEST');
  const fresh=()=>{try{return current()===true;}catch{return false;}};
  if(!fresh())return stop('UNKNOWN','EVOLUTION_PORT_STALE');
  let payload,requestRef;
  try{
   payload={role:p.role,id:p.id,revision:p.revision,scopeRef,sourceRef,input};
   requestRef=contentFingerprint(payload,p.requestBytes);
   const text=JSON.stringify({...payload,requestRef});
   if(Buffer.byteLength(text)>p.requestBytes)throw Error('EVOLUTION_PORT_LIMIT');
   // Transport is one actual native invocation, not a second runtime.
   return root.invokeOutcome(async()=>{
    if(!fresh())return stop('UNKNOWN','EVOLUTION_PORT_STALE');
    try{
     const raw=await this.#cli.run(p.executable,p.args,{stdin:text,signal:root.signal,maxInputBytes:p.requestBytes});
     if(!fresh())return stop('UNKNOWN','EVOLUTION_PORT_STALE');
     const reply=JSON.parse(raw);
     if(!reply||Object.keys(reply).length!==4||reply.id!==p.id||reply.revision!==p.revision||reply.requestRef!==requestRef)return stop('REJECT','EVOLUTION_PORT_BINDING');
     const result=decode(reply.value);
     if(result?.status!=='COMPLETE')return result?.status?result:stop('REJECT','EVOLUTION_PORT_RESULT');
     return {status:'COMPLETE',value:{value:result.value,provider:{role:p.role,id:p.id,revision:p.revision},requestRef,resultRef:contentFingerprint(result.value,p.responseBytes)}};
    }catch{return stop('FAILED','EVOLUTION_PORT_EXECUTION');}
   });
  }catch{return stop('REJECT','EVOLUTION_PORT_REQUEST');}
 }
}
