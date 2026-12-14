// Model-specific historical receipt normalization. No model execution in this adapter layer.
import assert from "node:assert/strict";
const need=(p,k)=>assert(p,k);
function pin(p,r){const i=p.identity;need(r.modelSha256===i.modelSHA256&&r.serverSha256===i.serverSHA256&&r.linkageReceiptSha256===i.linkageReceiptSHA256,"RUNTIME_PIN");if(r.runtimeCommit!==undefined)need(r.runtimeCommit===i.runtimeCommit,"RUNTIME_COMMIT")}
function runtime(p,r){pin(p,r);need(r.status==="TECH_PASS"&&r.probes.length===2&&r.headroomMiB>=1024,"NATIVE_RUNTIME");need(r.probes[1].usage.prompt_tokens>=2048&&r.probes.every(x=>x.residency.offloadedLayers.length===1&&x.residency.offloadedLayers[0][0]===x.residency.offloadedLayers[0][1]&&x.residency.modelBuffersMiB.every(b=>b[0]==="CUDA0")&&x.residency.kvBuffersMiB.every(b=>b[0]==="CUDA0")),"RESIDENCY")}
function mask(c){need(c.rows===6&&c.targets===c.trainTargets+c.calTargets&&c.trainTargets>0&&c.calTargets>0,"MASK");}
const result=(p,checks)=>({id:p.id,status:"PASS_HISTORICAL_RECEIPT_REGRESSION",checks,qualification:"NOT_QUALIFIED",dispatch:false});
export const historicalAdapters=[
 {id:"cpm2-historical-receipt/v1",architecture:"llama",kind:"REAL_HISTORICAL",regress(p,r){
  runtime(p,r.cpm2Runtime.receipt);
  const c=r.cpm2Compiler.repair.actual;pin(p,c.pins);mask(c.capture);need(c.capture.httpCppTokenParity&&c.capture.eogIds.includes(130073),"NATIVE_TOKEN_PARITY");
  const head=r["experience:d6612a4e038cd381ec685e5615c7dbbf636086ab"].actual,down=r["experience:059742eb20324dbe9a9a5cae27dd02d5dd1e7bdb"].actual,neg=r["experience:9fd11815c080b17e704ba9f253b0ec189843a7db"];
  for(const x of [head,down,neg.actual]){pin(p,x.pins);need(x.baseSHAAfter===p.identity.modelSHA256,"BASE_DRIFT")}
  need(head.status==="TECH_PASS"&&head.nativeParity.zeroHiddenMaxAbs===0&&head.nativeParity.zeroLogitMaxAbs===0&&head.fit.finalCE<head.fit.initialCE,"HEAD");
  need(down.status==="TECH_PASS"&&down.nativeParity.zeroExact&&down.nativeParity.frozenSwiGLUExact&&down.nativeParity.relativeDeltaError<.25&&down.nativeParity.deltaCosine>.95,"DOWN");
  need(neg.status==="BLOCKED_ATTEMPT_REVIEW"&&!neg.gateResults.relativeDeltaErrorPass&&!neg.gateResults.cosinePass&&neg.readback.parity.relativeDeltaError>1,"NEGATIVE");
  return result(p,["runtime","native-compiler","head-zero-reload","down-zero-reload","negative-preserved"])
 }},
 {id:"g12-historical-receipt/v1",architecture:"gemma4_unified",kind:"REAL_HISTORICAL",regress(p,r){
  runtime(p,r.g12Runtime.actual);const c=r.g12Compiler.actual;pin(p,c.pins);mask(c.capture);need(c.capture.httpCppTokenParity&&c.capture.eogIds.includes(106),"NATIVE_TOKEN_PARITY");
  const fit=r["experience:401df8d62cdca21d80f5eb0d68bf7962f268dcf3"],reload=r["experience:af215a40df94015cf1df83b05ce7bbe47e498954"],neg=r["experience:bcc2c66411505aeead4a3b0b5171ea57ad86ad04"];
  pin(p,reload.pins);need(fit.baseSHA256===p.identity.modelSHA256&&fit.updates===8&&fit.trainPositions===12&&fit.calPositions===7,"FIT");need(reload.status==="TECH_PASS_SCOPED"&&reload.baseUnchanged&&reload.metrics.zeroExact&&reload.metrics.frozenGEGLUExact&&reload.metrics.frozenAttentionExact&&reload.metrics.relativeRMS<.001,"RELOAD");
  need(neg.status==="CPU_FIT_NEGATIVE_NATIVE_NOT_ADMITTED"&&neg.native==="NOT_RUN"&&neg.predictedDeltaRMS<.001&&neg.trainCE[0]===neg.trainCE[1],"NEGATIVE");
  return result(p,["runtime","native-compiler","neutral-fit","zero-reload","negative-preserved"])
 }},
 {id:"moe-historical-receipt/v1",architecture:"minicpm5_moe",kind:"REAL_HISTORICAL",regress(p,r){
  runtime(p,r.moeRuntime);need(r.moeRuntime.reloadPass&&r.moeRuntime.fullGpuWeights,"RUNTIME_RELOAD");
  const c=r.moeCompiler.actual;need(c.modelSHA256===p.identity.modelSHA256&&c.nativeTokenizer==="LLAMA_CPP_VOCAB_ONLY"&&c.eogIds.includes(130073)&&c.fixtureChecks===19,"VOCAB");mask(c);
  const fit=r.moeFit.execution.receipt;need(r.moeFit.execution.baseSHAAfter===p.identity.modelSHA256&&fit.fit.finalCE<fit.fit.initialCE&&fit.reload.hiddenMaxAbs===0&&fit.reload.maxAbsPredictedVsReloaded<.00001,"HEAD");
  const q=r["experience:836547628c6217bc83de147f11ba1f695990d506"];
  need(q.prepare.parity.fp32.every(x=>!x.pass)&&q.prepare.parity.q8_ste.every(x=>x.pass)&&q.delta.repeatPass&&q.delta.rows.filter(x=>x.mode==="q8_ste").every(x=>x.pass),"Q8");
  pin(p,r.moeBranch.fit.base);need(r.moeBranch.fit.finals.length===3&&r.moeBranch.fit.finals.every(x=>x.zero.pass&&x.zero.max===0&&x.zero.routeExact&&x.parity),"HISTORICAL_BRANCH");
  const z=r.moeE59.actual;pin(p,z.pins);need(z.status==="TECH_PASS_SCOPED"&&z.baseSHAAfter===p.identity.modelSHA256&&z.server.byteAndTokenParity&&z.server.rows===6&&z.server.nativeEOG===130073&&z.zero.zeroExact&&z.zero.baseSHA256===z.zero.zeroSHA256&&z.zero.adapterSHA256===fit.fit.adapterSHA256&&z.newFit===0&&z.newGeneration===0,"E59_NATIVE_PARITY");
  const n=r.moeM172,rep=r.moeM180.actual.reproduction;need(n.metrics.base.jointCorrect===n.metrics.m172.jointCorrect&&n.fit.receipt.fit.trainCE<n.fit.receipt.fit.baseTrainCE,"M172_NEGATIVE");need(rep.historicalOnly&&rep.routes.internal.parityPass&&rep.routes.internal.metricExact&&rep.newTrainingUpdates===0,"M180_REPRODUCTION");
  need(["compiler","fit","reload"].every(k=>p.capabilities[k].state==="SCOPED_ACTUAL")&&p.capabilities.evaluation.state==="BLOCKED_REAL_RESIDUAL_AND_REFERENCE","SCOPED_ONLY");
  return result(p,["runtime","native-http-compiler","head-fit-zero-reload","quantized-forward-negative-and-positive","historical-internal-and-negative-reproduction"])
 }}
];
