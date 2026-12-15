import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {CandidateAssetElement} from '@kaicreator/dh-ext-asset';
import {SourceEvidenceElement} from '@kaicreator/dh-ext-evidence';
import {contentFingerprint} from '@kaicreator/dh-ext-data';

const ok=value=>({status:'COMPLETE',value});
const stop=(status,code)=>({status,reason:{code,message:code}});
const digest=value=>contentFingerprint(value,65536);
const validRef=value=>typeof value==='string'&&value.length>0&&value.length<=1024;
const session=()=>new StandardWorkflowSession({maxCalls:8,maxSteps:16,maxDepth:1});

/** Ordinary Business reference, not SDK runtime. Host owns scope, admission, verification and selection. */
export class EvolutionLifecycle {
  #assets;#feedback;#contract;#current;#admit;
  #preparedReceipts=new WeakMap();#stagedReceipts=new WeakMap();#observedReceipts=new WeakMap();
  constructor({assetDirectory,feedbackDirectory,rootContract,current,admitScope}){
    if(!validRef(rootContract)||typeof current!=='function'||typeof admitScope!=='function'||assetDirectory===feedbackDirectory)throw Error('EVOLUTION_HOST_CONTRACT');
    this.#contract=rootContract;this.#current=current;this.#admit=admitScope;
    this.#assets=new CandidateAssetElement(assetDirectory,rootContract);
    this.#feedback=new CandidateAssetElement(feedbackDirectory,rootContract);
  }
  #fresh(){try{return this.#current()===true;}catch{return false;}}
  #admitted(prepared){try{return this.#fresh()&&this.#validPrepared(prepared)&&this.#admit(prepared)===true;}catch{return false;}}
  #issue(registry,value){const ref=digest(value);registry.set(value,ref);return value;}
  #issued(registry,value){try{return value!==null&&typeof value==='object'&&registry.get(value)===digest(value);}catch{return false;}}
  async prepare({kind,scopeRef,revision,input,read,analyze,verify}){
    if(!['growth','repair'].includes(kind)||![scopeRef,revision].every(validRef))return stop('REJECT','EVOLUTION_SCOPE');
    const evidence=new SourceEvidenceElement(this.#contract,revision);let runRef;
    const outcome=await session().run(async root=>{
      runRef=root.runId;
      const observed=async(stage,actualInput,operation,fromStage)=>{
        if(!this.#fresh())return stop('UNKNOWN','EVOLUTION_STALE');
        const actual=await root.invokeOutcome(operation);
        evidence.observe({stage,runId:root.runId,scopeId:root.scopeId,implementation:'evolution-reference/'+stage,revision,input:actualInput,outcome:actual,...(fromStage?{fromStage}:{})});
        return this.#fresh()?actual:stop('UNKNOWN','EVOLUTION_STALE');
      };
      const source=await observed('source',input,()=>read(input));if(source.status!=='COMPLETE')return source;
      const plan=await observed('plan',source.value,()=>analyze(source.value),'source');if(plan.status!=='COMPLETE')return plan;
      const checked=await observed('verify',plan.value,()=>verify(plan.value),'plan');if(checked.status!=='COMPLETE')return checked;
      if(checked.value!==true)return stop('REJECT','EVOLUTION_OPPORTUNITY_INVALID');
      return ok({kind,scopeRef,revision,rootContract:this.#contract,opportunity:plan.value});
    });
    const lineage=evidence.finish(outcome,runRef);
    if(outcome.status!=='COMPLETE')return outcome;
    const prepared={...outcome.value,evidence:lineage};
    try{return ok(this.#issue(this.#preparedReceipts,{...prepared,sourceRef:digest(prepared)}));}catch{return stop('FAILED','EVOLUTION_PREPARED_NOT_SERIALIZABLE');}
  }
  #validPrepared(prepared){try{const {sourceRef,...data}=prepared;return this.#issued(this.#preparedReceipts,prepared)&&prepared.rootContract===this.#contract&&sourceRef===digest(data)&&prepared.evidence.terminal.status==='COMPLETE'&&prepared.evidence.validation==='PASSED';}catch{return false;}}
  /** Provider called only after trusted host's exact scope admission; proposal is not adoption. */
  async stage(prepared,provider){
    if(!this.#validPrepared(prepared))return stop('REJECT','EVOLUTION_EVIDENCE_INVALID');
    if(!this.#admitted(prepared))return stop('UNKNOWN','EVOLUTION_SCOPE_NOT_ADMITTED');
    return session().run(async root=>{
      const candidate=await root.invokeOutcome(()=>this.#admitted(prepared)?provider(prepared,root):stop('UNKNOWN','EVOLUTION_SCOPE_NOT_ADMITTED'));if(candidate.status!=='COMPLETE')return candidate;
      if(!this.#admitted(prepared))return stop('UNKNOWN','EVOLUTION_SCOPE_NOT_ADMITTED');
      const a=candidate.value;
      if(a.rootContract!==this.#contract||a.sourceRef!==prepared.sourceRef)return stop('REJECT','EVOLUTION_CANDIDATE_LINEAGE');
      const ref=await root.invokeOutcome(async()=>this.#admitted(prepared)?ok(await this.#assets.store(a)):stop('UNKNOWN','EVOLUTION_SCOPE_NOT_ADMITTED'));if(ref.status!=='COMPLETE')return ref;
      return this.#admitted(prepared)?ok(this.#issue(this.#stagedReceipts,{candidateRef:ref.value,sourceRef:prepared.sourceRef,scopeRef:prepared.scopeRef})):stop('UNKNOWN','EVOLUTION_STALE');
    });
  }
  async select(prepared,staged,selection,verify,authorize){
    if(!this.#validPrepared(prepared)||!this.#issued(this.#stagedReceipts,staged)||staged.sourceRef!==prepared.sourceRef||staged.scopeRef!==prepared.scopeRef)return stop('REJECT','EVOLUTION_CANDIDATE_LINEAGE');
    if(!this.#admitted(prepared))return stop('UNKNOWN','EVOLUTION_SCOPE_NOT_ADMITTED');
    const pinned=Object.freeze({...selection});
    return this.#assets.adopt(pinned,staged.candidateRef,asset=>asset.sourceRef===prepared.sourceRef&&this.#issued(this.#stagedReceipts,staged)&&this.#admitted(prepared)?verify(asset):stop('REJECT','EVOLUTION_CANDIDATE_LINEAGE'),(ref,validationRef)=>this.#issued(this.#stagedReceipts,staged)&&this.#admitted(prepared)&&authorize(ref,validationRef),()=>this.#issued(this.#stagedReceipts,staged)&&this.#admitted(prepared));
  }
  /** New actual Task run. Host owns passed selection and validation; no hot update. */
  async consume(selection,input,execute,verify){
    const activeRef=selection.activeRef;let runRef,entered=false;
    const outcome=await session().run(async root=>{
      runRef=root.runId;if(!this.#fresh())return stop('UNKNOWN','EVOLUTION_STALE');
      const loaded=await root.invoke(()=>this.#assets.read(activeRef));if(loaded.status!=='COMPLETE')return loaded;
      const result=await root.invokeOutcome(()=>{if(!this.#fresh())return stop('UNKNOWN','EVOLUTION_STALE');entered=true;return execute(loaded.value,input);});
      if(result.status!=='COMPLETE')return result;
      const verified=await root.invokeOutcome(()=>this.#fresh()?verify(loaded.value,input,result.value):stop('UNKNOWN','EVOLUTION_STALE'));if(verified.status!=='COMPLETE')return verified;
      if(!this.#fresh())return stop('UNKNOWN','EVOLUTION_STALE');
      return verified.value===true?result:stop('REJECT','EVOLUTION_CONSUMER_INVALID');
    });
    const observed={runRef,activeRef,entered,outcome};
    try{return this.#issue(this.#observedReceipts,observed);}catch{return {runRef,activeRef,entered,outcome:stop('UNKNOWN','EVOLUTION_OBSERVATION_NOT_SERIALIZABLE')};}
  }
  /** Immutable feedback; identical actual observation + reason maps to the same ref. */
  async recordFeedback(selection,observation,reason){
    if(!this.#fresh()||!this.#issued(this.#observedReceipts,observation)||!observation.entered||observation.activeRef!==selection.activeRef||![observation.runRef,reason].every(validRef))return stop('REJECT','EVOLUTION_FEEDBACK_BINDING');
    return session().run(root=>root.invokeOutcome(async()=>this.#fresh()&&this.#issued(this.#observedReceipts,observation)?ok(await this.#feedback.store({id:'evolution-feedback',revision:'1',rootContract:this.#contract,sourceRef:observation.runRef,content:{observation,reason}})):stop('UNKNOWN','EVOLUTION_STALE')));
  }
  async rollback(selection,feedbackRef,verify,authorize){
    if(!this.#fresh())return stop('UNKNOWN','EVOLUTION_STALE');
    const loaded=await session().run(root=>root.invoke(()=>this.#feedback.read(feedbackRef)));
    if(loaded.status!=='COMPLETE')return stop('REJECT','EVOLUTION_FEEDBACK_MISSING');
    const feedback=loaded.value;
    if(feedback.content.observation.activeRef!==selection.activeRef||!feedback.content.observation.entered)return stop('REJECT','EVOLUTION_FEEDBACK_BINDING');
    const pinned=Object.freeze({...selection});
    return this.#assets.rollback(pinned,asset=>this.#fresh()?verify(asset,feedback):stop('UNKNOWN','EVOLUTION_STALE'),(ref,validationRef)=>this.#fresh()&&authorize(ref,validationRef),()=>this.#fresh());
  }
}
