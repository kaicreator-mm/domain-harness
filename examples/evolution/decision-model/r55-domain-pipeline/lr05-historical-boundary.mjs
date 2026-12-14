import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';

// Fixed historical aggregate receipts only. No model, feature, label or prospective access.
export const sources=Object.freeze({
 portfolio:Object.freeze({path:'../r53-modern-dm2/THREE_MODEL_PORTFOLIO.json',blob:'c3ce1943e9cf1cdbc996b85e4ea0226e35e5c5a4'}),
 diagnostic:Object.freeze({path:'./residual01-portfolio-actual-disposition.json',blob:'2a6f4d4354ad07a08d9f70b570d8a8619ffc48b8'}),
 balanced:Object.freeze({path:'./adapt10-balanced-disposition.json',blob:'91c03a8a0ae381cfbbcc9a6ebb28fc2773b1a7f7'})
});
export function readPinned(source,read=path=>fs.readFileSync(new URL(path,import.meta.url))){
 const b=read(source.path);assert(Buffer.isBuffer(b),'SOURCE_BYTES');
 const blob=createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex');
 assert.equal(blob,source.blob,'HISTORICAL_RECEIPT_CHANGED');
 return JSON.parse(b.toString('utf8'));
}
const guard=()=>({qualification:'NOT_QUALIFIED',candidateSelected:false,adoption:false,dispatch:false});
const diagnosticMetrics=x=>({expressions:x.expressions,validExpressions:x.validExpressions??null,spans:x.spans,spanMatched:x.spanMatched,substantive:x.substantive,substantiveMatched:x.substantiveMatched,conflicts:x.conflicts,conflictsRetained:x.conflictsRetained});
export function buildHistoricalBoundary(){
 const p=readPinned(sources.portfolio),d=readPinned(sources.diagnostic),b=readPinned(sources.balanced);
 assert.equal(d.qualification,'NOT_QUALIFIED');assert.equal(b.qualification,'NOT_QUALIFIED');
 assert.equal(d.status,'THREE_MODEL_ACTUAL_DIAGNOSTICS_COMPLETE_NONE_QUALIFIED');
 assert.equal(b.status,'ACTUAL_BALANCED_TRAIN_ONLY_CONTROL_COMPLETE_NOT_QUALIFIED');
 assert.equal(d.admitted,0);assert.equal(d.fixedScope.spans,820);assert.equal(d.fixedScope.substantive,234);
 const models=p.models.map(m=>{
  const a=d.models[m.id]?.assessment;
  const total=a?.total??(m.id==='gemma-4-12b'?d.gemma.total:null);
  assert(total,'UNKNOWN_MODEL');assert.equal(total.spans,d.fixedScope.spans);assert.equal(total.substantive,d.fixedScope.substantive);
  return {id:m.id,architecture:m.architecture,metadataIdentity:{revision:m.final.rev,ggufSha256:m.gguf.sha256},identityLimit:'HISTORICAL_METADATA_PIN_NOT_RUNTIME_QUALIFICATION',historicalDiagnostic:diagnosticMetrics(total),historicalGpu:a?{peakMiB:a.gpu.peakMiB,wallSeconds:a.gpu.wallSeconds,finalMiB:a.gpu.finalMiB}:null,resourceLimit:a?'HISTORICAL_DIAGNOSTIC_ONLY':'NOT_REPORTED_IN_THIS_AGGREGATE_RECEIPT',boundary:'NO_STANDALONE_SEMANTIC_QUALIFICATION_ON_THIS_DIAGNOSTIC',...guard()};
 });
 assert.equal(models.length,3);
 const controls=Object.entries(b.results).map(([id,x])=>({id,groupOut:{flat:x.groupOut.flat.correct,factor:x.groupOut.factor.correct,macroRecall:x.groupOut.factor.macroRecall},sourceFamilyOut:{flat:x.sourceFamilyOut.flat.correct,factor:x.sourceFamilyOut.factor.correct,macroRecall:x.sourceFamilyOut.factor.macroRecall,propositionMatchRecall:x.sourceFamilyOut.proposition.matchRecall,bindingCorrect:x.sourceFamilyOut.bindingOnTrueMatch.correct,bindingTotal:x.sourceFamilyOut.bindingOnTrueMatch.total},denominator:b.coordinates,...guard()}));
 assert.equal(controls.length,4);assert.equal(b.majority.total,b.coordinates);
 return {schema:'dh-r55-lr05-historical-boundary/v1',status:'SCOPED_HISTORICAL_PREPARATION_ONLY',sources,diagnostic:{scope:d.fixedScope,ruleBaseline:diagnosticMetrics(d.ruleBaseline),models,limits:d.limits},trainControls:{majority:b.majority.correct,denominator:b.coordinates,controls,limits:'Same author train pool; source-family-out retains claim identities. Not independent calibration. No further same-pool tuning.'},next:'INDEPENDENT_CALIBRATION_BLOCKED_PENDING_AUTHORIZED_TOOL_RESOLUTION',...guard()};
}
export function lookupHistoricalBoundary(id){
 const c=buildHistoricalBoundary(),rows=[...c.diagnostic.models,...c.trainControls.controls];
 const match=rows.find(x=>x.id===id);
 return match?{status:'HISTORICAL_EVIDENCE_ONLY',row:match,...guard()}:{status:'UNKNOWN_SCOPE',...guard()};
}
