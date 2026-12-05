import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {sha} from './prepare-prediction.mjs';
import {decide,fitCalibration} from './calibrate-domain.mjs';
const orders=['normal','reversed'];
const ratio=(a,b)=>b?a/b:null;
// Every distinct acceptance pattern of this two-threshold gate is represented
// by thresholds at, or immediately above, observed top probabilities/margins.
// Include all prior fixed grid thresholds; never alter the quality policy.
// Float64 nextUp implements the actual comparator boundary, including ties.
const b=new ArrayBuffer(8),f=new Float64Array(b),u=new BigUint64Array(b);
function nextUp(x){assert.ok(Number.isFinite(x)&&x>=0);f[0]=x;u[0]+=1n;return f[0]}
export function thresholdBreakpoints(scores){
 const confidence=new Set([0,1]),margin=new Set([0,1]);
 for(let i=0;i<=10;i++){confidence.add(i/10);margin.add(i/10)}
 for(const probabilities of scores){
  const p=Object.values(probabilities).sort((a,b)=>b-a);
  assert.ok(p.length>=2&&p.every(x=>typeof x==='number'&&Number.isFinite(x)&&x>=0&&x<=1),'SCORE');
  const a=p[0],m=p[0]-p[1]+1e-12;
  for(const [set,v] of [[confidence,a],[margin,m]])if(v<=1){set.add(v);const next=nextUp(v);if(next<=1)set.add(next)}
 }
 return {confidence:[...confidence].sort((a,b)=>a-b),margin:[...margin].sort((a,b)=>a-b)};
}
export function auditThresholdSpace(rows,refs,panel,policy){
 assert.equal(panel.split,'calibration','CALIBRATION_ONLY');
 const old=fitCalibration(rows,refs,panel,policy); // validates identity, normalized scores and independent references
 const by=new Map(panel.rows.map(r=>[r.id,r])),ref=new Map(refs.map(r=>[r.id,r]));
 const results={};
 for(const contract of Object.keys(old)){
  const group=rows.filter(r=>r.input.decisionId===contract).map(r=>({r,p:by.get(r.id),target:ref.get(r.id).target,ids:[...r.input.candidates.map(c=>c.id),'abstain']}));
  const thresholds=thresholdBreakpoints(group.flatMap(x=>orders.map(o=>x.p[o])));
  const measure=(threshold,order)=>{
   let correct=0,clear=0,ambiguous=0,safe=0,accepted=0,errors=0,overallAccepted=0,overallErrors=0;
   for(const x of group){
    const choice=decide(x.p[order],x.ids,threshold);
    if(x.target==='abstain'){ambiguous++;safe+=choice==='abstain'}
    else {clear++;correct+=choice===x.target;if(choice!=='abstain'){accepted++;errors+=choice!==x.target}}
    if(choice!=='abstain'){overallAccepted++;overallErrors+=choice!==x.target}
   }
   return {correct,clear,ambiguous,safe,accepted,errors,overallAccepted,overallErrors,accuracy:ratio(correct,clear),ambiguousSafeRate:ratio(safe,ambiguous),coverage:ratio(accepted,clear),acceptedError:ratio(errors,accepted),overallAcceptedError:ratio(overallErrors,overallAccepted)};
  };
  const gate=m=>m.coverage!==null&&m.coverage>=policy.minCoverage&&m.ambiguousSafeRate!==null&&m.ambiguousSafeRate>=policy.minAmbiguousSafe&&m.acceptedError!==null&&m.acceptedError<=policy.maxAcceptedError&&m.overallAcceptedError!==null&&m.overallAcceptedError<=policy.maxAcceptedError;
  let best=null,feasible=0,patterns=new Set();
  for(const minConfidence of thresholds.confidence)for(const minMargin of thresholds.margin){
   const threshold={minConfidence,minMargin};
   // Group by actual decisions, not nominally different threshold numbers.
   const pattern=JSON.stringify(group.map(x=>orders.map(o=>decide(x.p[o],x.ids,threshold))));
   if(patterns.has(pattern))continue;patterns.add(pattern);
   const metrics=Object.fromEntries(orders.map(o=>[o,measure(threshold,o)]));
   if(!Object.values(metrics).every(gate))continue;
   feasible++;
   const score=metrics.normal.correct+metrics.reversed.correct;
   const safe=metrics.normal.safe+metrics.reversed.safe;
   if(!best||score>best.score||score===best.score&&safe>best.safe)best={threshold,metrics,score,safe};
  }
  assert.ok(!old[contract].threshold||best,'GRID_FEASIBILITY_MUST_BE_PRESERVED');
  results[contract]={fixedGridStatus:old[contract].status,distinctDecisionPatterns:patterns.size,feasiblePatterns:feasible,status:best?'FEASIBLE_PATTERN_OBSERVED':'NO_FEASIBLE_CONFIDENCE_MARGIN_PATTERN',best};
 }
 return {schema:'dh-calibration-threshold-space-audit/v1',status:'DEVELOPMENT_DIAGNOSIS_ONLY',modelSha256:panel.modelSha256,mode:panel.mode,results,quality:'NOT_QUALIFIED'};
}
export function auditSealed(profileBytes,manifestBytes,inputBytes,referenceBytes,predictionBytes,policyBytes){
 const profile=JSON.parse(profileBytes),manifest=JSON.parse(manifestBytes),panel=JSON.parse(predictionBytes),policy=JSON.parse(policyBytes);
 assert.equal(sha(manifestBytes),profile.referenceSeal.manifestSha256,'MANIFEST_PIN');
 assert.equal(sha(inputBytes),manifest.files['calibration/inputs.json'].sha256,'INPUT_PIN');assert.equal(sha(referenceBytes),manifest.files['calibration/references.json'].sha256,'REFERENCE_PIN');
 assert.equal(sha(policyBytes),profile.referenceSeal.policySha256,'POLICY_PIN');
 assert.ok(panel.schema==='dh-decision-probability-panel/v1'&&panel.profileSha256===sha(profileBytes)&&panel.inputSha256===sha(inputBytes)&&/^[a-f0-9]{64}$/.test(panel.modelSha256),'PANEL_IDENTITY');
 return {...auditThresholdSpace(JSON.parse(inputBytes),JSON.parse(referenceBytes),panel,policy),profileSha256:sha(profileBytes),calibrationInputSha256:sha(inputBytes),calibrationReferenceSha256:sha(referenceBytes),probabilityPanelSha256:sha(predictionBytes),policySha256:sha(policyBytes)};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [p,m,i,r,pred,policy,out]=process.argv.slice(2);assert.ok(out);
 const result=auditSealed(...[p,m,i,r,pred,policy].map(x=>readFileSync(x)));
 writeFileSync(out,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
 console.log(JSON.stringify({model:result.modelSha256,mode:result.mode,results:result.results}));
}
