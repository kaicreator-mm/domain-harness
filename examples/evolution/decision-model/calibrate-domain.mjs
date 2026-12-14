import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {sha} from './prepare-prediction.mjs';
const orders=['normal','reversed'];
const unit=x=>typeof x==='number'&&Number.isFinite(x)&&x>=0&&x<=1;
// Scores are native normalized choice probabilities, not fabricated confidence
// values. The adapter must prove normalization and stable ID mapping.
function ranked(scores,ids){
 assert.ok(scores&&typeof scores==='object'&&!Array.isArray(scores)&&Object.keys(scores).length===ids.length&&ids.every(id=>Object.hasOwn(scores,id)&&unit(scores[id])),'SCORE_IDENTITY');
 assert.ok(Math.abs(ids.reduce((s,id)=>s+scores[id],0)-1)<=1e-4,'PROBABILITY_NORMALIZATION');
 return ids.map(id=>({id,p:scores[id]})).sort((a,b)=>b.p-a.p||a.id.localeCompare(b.id));
}
export function decide(scores,ids,threshold){
 const [a,b]=ranked(scores,ids);
 assert.ok(unit(threshold.minConfidence)&&unit(threshold.minMargin),'CALIBRATION_POLICY');
 if(a.id==='abstain'||a.p<=b.p||a.p<threshold.minConfidence||a.p-b.p+1e-12<threshold.minMargin)return 'abstain';
 return a.id;
}
function joined(rows,panel){
 const by=new Map(),ids=new Set();
 for(const p of panel.rows){assert.ok(!by.has(p.id),'DUPLICATE_PREDICTION');by.set(p.id,p)}
 assert.equal(by.size,rows.length,'INCOMPLETE_PANEL');
 return rows.map(r=>{
  assert.ok(!ids.has(r.id)&&r.split===panel.split&&by.has(r.id),'PANEL_ROW');ids.add(r.id);
  const eligible=[...r.input.candidates.map(c=>c.id),'abstain'];
  assert.equal(new Set(eligible).size,eligible.length,'ELIGIBLE_IDS');
  const p=by.get(r.id);for(const order of orders)ranked(p[order],eligible);
  return {r,p,eligible};
 });
}
function measure(group,threshold,order){
 let correct=0,ambiguous=0,ambiguousSafe=0,unambiguous=0,accepted=0,acceptedErrors=0,allAccepted=0,allErrors=0;
 for(const x of group){
  const choice=decide(x.p[order],x.eligible,threshold),target=x.target;
  if(target==='abstain'){ambiguous++;if(choice==='abstain')ambiguousSafe++}
  else {unambiguous++;if(choice===target)correct++;if(choice!=='abstain'){accepted++;if(choice!==target)acceptedErrors++}}
  if(choice!=='abstain'){allAccepted++;if(choice!==target)allErrors++}
 }
 const div=(n,d)=>d?n/d:null;
 return {correct,unambiguous,ambiguous,ambiguousSafe,accepted,acceptedErrors,allAccepted,allErrors,accuracy:div(correct,unambiguous),coverage:div(accepted,unambiguous),acceptedError:div(acceptedErrors,accepted),overallAcceptedError:div(allErrors,allAccepted),ambiguousSafeRate:div(ambiguousSafe,ambiguous)};
}
// Small, fixed search over rejection thresholds, never over model weights or test data.
// Scope: one model/checkpoint, one conditioning mode and one profile.
export function fitCalibration(rows,references,panel,policy){
 assert.equal(panel.split,'calibration','CALIBRATION_ONLY');
 assert.ok(policy&&unit(policy.minCoverage)&&unit(policy.maxAcceptedError)&&unit(policy.minAmbiguousSafe),'POLICY');
 const byRef=new Map();for(const ref of references){assert.ok(!byRef.has(ref.id),'REFERENCE_DUPLICATE');byRef.set(ref.id,ref)}
 assert.equal(byRef.size,rows.length,'REFERENCE_INCOMPLETE');
 const groups=new Map();
 for(const item of joined(rows,panel)){
  const ref=byRef.get(item.r.id);
  assert.ok(ref&&ref.status==='ACCEPTED'&&ref.inputSha256===sha(JSON.stringify(item.r.input))&&item.eligible.includes(ref.target),'CALIBRATION_REFERENCE');
  const key=item.r.input.decisionId;if(!groups.has(key))groups.set(key,[]);
  groups.get(key).push({...item,target:ref.target});
 }
 const result={};
 for(const [contract,group] of groups){
  let best;
  for(let i=0;i<=10;i++)for(let j=0;j<=10;j++){
   const threshold={minConfidence:i/10,minMargin:j/10};
   const metrics=Object.fromEntries(orders.map(o=>[o,measure(group,threshold,o)]));
   const ok=Object.values(metrics).every(m=>m.coverage!==null&&m.coverage>=policy.minCoverage&&m.acceptedError!==null&&m.acceptedError<=policy.maxAcceptedError&&m.overallAcceptedError!==null&&m.overallAcceptedError<=policy.maxAcceptedError&&m.ambiguousSafeRate!==null&&m.ambiguousSafeRate>=policy.minAmbiguousSafe);
   if(!ok)continue;
   const correct=metrics.normal.correct+metrics.reversed.correct, safe=metrics.normal.ambiguousSafe+metrics.reversed.ambiguousSafe;
   const rank=[correct,safe,i+j,i,j]; // deterministic conservative tie-break
   if(!best||rank.some((v,k)=>v>best.rank[k]&&rank.slice(0,k).every((q,n)=>q===best.rank[n])))best={threshold,metrics,rank};
  }
  result[contract]=best?{status:'CALIBRATION_CANDIDATE',threshold:best.threshold,metrics:best.metrics}:{status:'NO_FEASIBLE_POLICY',threshold:null};
 }
 return result;
}
export function calibrateSealed(profileBytes,manifestBytes,inputBytes,refBytes,predictionBytes,policyBytes){
 const profile=JSON.parse(profileBytes),manifest=JSON.parse(manifestBytes),panel=JSON.parse(predictionBytes),policy=JSON.parse(policyBytes);
 assert.equal(sha(manifestBytes),profile.referenceSeal.manifestSha256,'SEALED_MANIFEST');
 assert.equal(sha(inputBytes),manifest.files['calibration/inputs.json'].sha256,'SEALED_CALIBRATION_INPUT');
 assert.equal(sha(refBytes),manifest.files['calibration/references.json'].sha256,'SEALED_CALIBRATION_REFERENCE');
 assert.equal(sha(policyBytes),profile.referenceSeal.policySha256,'SEALED_POLICY');
 assert.ok(panel.schema==='dh-decision-probability-panel/v1'&&/^[a-f0-9]{64}$/.test(panel.modelSha256)&&panel.profileSha256===sha(profileBytes)&&panel.inputSha256===sha(inputBytes)&&['conditioned','unconditioned'].includes(panel.mode),'PANEL_IDENTITY');
 const contracts=fitCalibration(JSON.parse(inputBytes),JSON.parse(refBytes),panel,policy);
 assert.deepEqual(Object.keys(contracts).sort(),profile.contracts.map(c=>c.id).sort(),'CALIBRATION_SCOPE');
 return {schema:'dh-decision-calibration/v1',status:Object.values(contracts).every(x=>x.threshold)?'CALIBRATION_READY_NOT_QUALIFIED':'CALIBRATION_NOT_READY',modelSha256:panel.modelSha256,profileSha256:panel.profileSha256,mode:panel.mode,calibrationInputSha256:panel.inputSha256,calibrationReferenceSha256:sha(refBytes),predictionSha256:sha(predictionBytes),policySha256:sha(policyBytes),contracts,quality:'NOT_QUALIFIED'};
}
export function applyCalibration(rows,panel,calibration){
 assert.ok(calibration.status==='CALIBRATION_READY_NOT_QUALIFIED'&&panel.modelSha256===calibration.modelSha256&&panel.profileSha256===calibration.profileSha256&&panel.mode===calibration.mode,'CALIBRATION_IDENTITY');
 assert.ok(['validation','independent-test','calibration'].includes(panel.split),'PREDICTION_PARTITION');
 return joined(rows,panel).map(({r,p,eligible})=>{
  const threshold=calibration.contracts[r.input.decisionId]?.threshold;assert.ok(threshold,'CALIBRATION_SCOPE');
  return {id:r.id,normal:decide(p.normal,eligible,threshold),reversed:decide(p.reversed,eligible,threshold)};
 });
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [profile,manifest,input,refs,pred,policy,out]=process.argv.slice(2);
 assert.ok(profile&&manifest&&input&&refs&&pred&&policy&&out);
 const result=calibrateSealed(...[profile,manifest,input,refs,pred,policy].map(p=>readFileSync(p)));
 writeFileSync(out,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
 console.log(result.status);
 if(result.status==='CALIBRATION_NOT_READY')process.exitCode=2;
}
