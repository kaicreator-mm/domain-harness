// Resource planning only; no dispatch or runtime qualification.
export function resourceEstimate(model,config,context,bytesPerScalar=2){
  if(!Number.isSafeInteger(context)||context<1||![1,2,4].includes(bytesPerScalar))throw Error("INVALID_CONTEXT_OR_DTYPE");
  const c=config.text,weightBytes=model.gguf.bytes;
  if(!Number.isSafeInteger(weightBytes)||weightBytes<=0||!Number.isSafeInteger(c.num_key_value_heads)||c.num_key_value_heads<=0||context>c.max_position_embeddings)throw Error("INVALID_SOURCE");
  if(config.rev!==model.final.rev||config.repo!==model.final.repo)throw Error("MODEL_CONFIG_IDENTITY");
  const groups=c.layer_types?c.layer_types.map(t=>{if(t==="sliding_attention")return {width:c.head_dim,tokens:Math.min(context,c.sliding_window)};if(t==="full_attention")return {width:c.global_head_dim,tokens:context};throw Error("UNKNOWN_LAYER_TYPE")}):Array.from({length:c.num_hidden_layers},()=>({width:c.head_dim,tokens:context}));
  if(groups.length!==c.num_hidden_layers||groups.some(g=>!Number.isSafeInteger(g.width)||g.width<=0||!Number.isSafeInteger(g.tokens)||g.tokens<=0))throw Error("INVALID_LAYER_GEOMETRY");
  const kv=(swa)=>groups.reduce((n,g)=>n+2*bytesPerScalar*c.num_key_value_heads*g.width*(swa?g.tokens:context),0);
  return {id:model.id,context,concurrency:1,bytesPerScalar,weightFileBytes:weightBytes,kvWindowBoundedBytes:kv(true),kvFullAllocationScenarioBytes:kv(false),filePlusWindowKVBytes:weightBytes+kv(true),filePlusFullKVBytes:weightBytes+kv(false),status:"ESTIMATE_ONLY_NOT_RUNTIME_QUALIFIED",assumption:"Separate K and V arrays, declared KV heads applied to all layers; no shared K/V storage credit; full-context scenario does not include padding, scratch, activation, allocator, driver or other buffers."};
}
export function runTests(P,A){
  const m=P.models[0],g=P.models[1],a=A.configMetadata[0],b=A.configMetadata[1],r=resourceEstimate(m,a,4096),s=resourceEstimate(g,b,4096);
  let checks=0;function check(x){if(!x)throw Error("CHECK_"+(checks+1));checks++}
  function rejects(fn){try{fn();return false}catch{return true}}
  check(r.kvWindowBoundedBytes===176160768);check(r.kvFullAllocationScenarioBytes===r.kvWindowBoundedBytes);
  check(s.kvWindowBoundedBytes===872415232);check(s.kvFullAllocationScenarioBytes===1879048192);
  check(resourceEstimate(g,b,1024).kvWindowBoundedBytes===resourceEstimate(g,b,1024).kvFullAllocationScenarioBytes);
  check(resourceEstimate(g,b,8192).kvWindowBoundedBytes-s.kvWindowBoundedBytes===536870912);
  check(resourceEstimate(m,a,8192).kvWindowBoundedBytes===2*r.kvWindowBoundedBytes);
  check(resourceEstimate(m,a,4096,1).kvWindowBoundedBytes*2===r.kvWindowBoundedBytes);
  check(s.filePlusFullKVBytes===g.gguf.bytes+s.kvFullAllocationScenarioBytes);
  check(rejects(()=>resourceEstimate(m,b,4096)));check(rejects(()=>resourceEstimate(m,a,0)));check(rejects(()=>resourceEstimate(m,a,131073)));check(rejects(()=>resourceEstimate(g,{...b,text:{...b.text,layer_types:["unknown"]}},4096)));
  check([r,s].every(x=>x.status==="ESTIMATE_ONLY_NOT_RUNTIME_QUALIFIED"));
  return checks;
}
