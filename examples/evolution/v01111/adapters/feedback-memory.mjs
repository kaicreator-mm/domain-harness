import {StandardWorkflowSession} from '@kaicreator/domain-harness';
const ok=value=>({status:'COMPLETE',value});
const rejected=(status,code)=>({status,reason:{code,message:code}});
const isDigest=value=>typeof value==='string'&&/^[a-f0-9]{64}$/u.test(value);
export function isFeedbackPointer(v){return v!==null&&typeof v==='object'&&Object.keys(v).length===3&&isDigest(v.feedbackRef)&&isDigest(v.activeRef)&&typeof v.runRef==='string'&&v.runRef.length>0&&v.runRef.length<=128;}
/** Host-registered app Memory; it contains an observed feedback pointer, never adoption authority. */
export function feedbackMemoryDomain({confirmObservation}){
  if(typeof confirmObservation!=='function')throw Error('EVOLUTION_MEMORY_HOST');
  return {id:'evolution-feedback',pin:'v1',fields:{feedback:{codec:{id:'evolution-feedback-pointer',version:1,encode:value=>{if(!isFeedbackPointer(value))throw Error('EVOLUTION_MEMORY_SHAPE');return value;},decode:value=>isFeedbackPointer(value)?{kind:'accepted',value}:{kind:'rejected',code:'CODEC_INVALID'}},scopes:['app'],maxEntries:16,retentionMs:60000,confirm:c=>{
    const s=c.provenance[0];
    return c.origin==='authority'&&c.provenance.length===1&&isFeedbackPointer(c.value)&&s?.sourceId===c.value.runRef&&s.revision===c.value.feedbackRef&&confirmObservation(c.value,s.scope)===true?{kind:'accepted',value:{value:c.value,confirmation:{status:'observed',source:s}}}:{kind:'rejected',code:'SCOPE_DENIED'};
  }}}};
}
export class FeedbackMemoryAdapter {
  #memory;#scope;
  constructor(memory,scope){if(scope.kind!=='app'||!scope.id)throw Error('EVOLUTION_MEMORY_SCOPE');this.#memory=memory;this.#scope=Object.freeze({...scope});}
  capture(pointer){if(!isFeedbackPointer(pointer))return {kind:'rejected',code:'CODEC_INVALID'};return this.#memory.capture('feedback',this.#scope,{value:pointer,origin:'authority',sources:[],provenance:[{sourceId:pointer.runRef,revision:pointer.feedbackRef,scope:this.#scope}]});}
  /** Bounded host management query, not live continuation context. Actual reference checked by consumer. */
  query(limit=16){return this.#memory.query('feedback',{scope:this.#scope,limit,maxExamined:16});}
  read(ref){return this.#memory.read('feedback',ref);}
  async consume(ref,activeRef,verifyPointer,execute){return new StandardWorkflowSession({maxCalls:3,maxSteps:6,maxDepth:0}).run(async root=>{
    const read=await root.invoke(()=>this.read(ref));if(read.status!=='COMPLETE')return read;
    if(read.value.kind!=='accepted')return rejected('UNKNOWN','EVOLUTION_MEMORY_NOT_CURRENT');
    const pointer=read.value.value.value;
    if(pointer.activeRef!==activeRef)return rejected('REJECT','EVOLUTION_MEMORY_SELECTION_MISMATCH');
    const verified=await root.invokeOutcome(()=>verifyPointer(pointer));if(verified.status!=='COMPLETE')return verified;
    if(verified.value!==true)return rejected('UNKNOWN','EVOLUTION_MEMORY_SOURCE_UNVERIFIED');
    return root.invokeOutcome(()=>{const current=this.read(ref);if(current.kind!=='accepted'||JSON.stringify(current.value.value)!==JSON.stringify(pointer))return rejected('UNKNOWN','EVOLUTION_MEMORY_NOT_CURRENT');return execute(pointer);});
  });}
}
