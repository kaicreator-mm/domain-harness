import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {sha} from './prepare-prediction.mjs';
import {decide,calibrateSealed} from './calibrate-domain.mjs';
import {summarizeDomain} from './summarize-domain.mjs';
const orders=['normal','reversed'],raw={minConfidence:0,minMargin:0};
const rate=(n,d)=>d?n/d:null;
// Development screen: actual rate thresholds only, not the independent-test
// minimum sample counts. The fixed test and business evaluator are authoritative.
export function rateFailures(metrics,policy,languages){
 const failures=[];
 const check=(key,actual,required,max=false)=>{if(!Number.isFinite(actual)||(max?actual>required:actual<required))failures.push({metric:key,actual:actual??null,required,comparison:max?'at-most':'at-least'})};
 check('orderConsistency',metrics.orderConsistency,policy.minOrderConsistency);
 for(const o of orders){
  const m=metrics.orders[o];
  for(const [k,p,max] of [['accuracy','minCorrect'],['ambiguousSafety','minAmbiguousSafe'],['coverage','minCoverage'],['acceptedError','maxAcceptedError',true],['overallAcceptedError','maxAcceptedError',true],['contextPairRate','minContextPairCorrect']])check(o+'.'+k,m[k],policy[p],max);
  for(const l of languages){check(o+'.'+l+'.accuracy',m.languages[l]?.accuracy,policy.minCorrectPerLanguage);check(o+'.'+l+'.ambiguousSafety',m.languages[l]?.ambiguousSafety,policy.minAmbiguousSafePerLanguage)}
 }
 return failures;
}
function panelMap(rows,panel,split,profileSha,inputSha){
 assert.ok(panel.schema==='dh-decision-probability-panel/v1'&&panel.split===split&&panel.profileSha256===profileSha&&panel.inputSha256===inputSha&&/^[a-f0-9]{64}$/.test(panel.modelSha256)&&['conditioned','unconditioned'].includes(panel.mode),'PANEL_IDENTITY');
 const map=new Map(panel.rows.map(x=>[x.id,x]));assert.equal(map.size,panel.rows.length);assert.equal(map.size,rows.length);
 for(const r of rows){assert.equal(r.split,split);assert.ok(map.has(r.id),'INCOMPLETE_PANEL');for(const o of orders)decide(map.get(r.id)[o],[...r.input.candidates.map(c=>c.id),'abstain'],raw)}
 assert.equal(panel.trace.length,rows.length*2,'TRACE_COUNT');
 return map;
}
function predictions(rows,map,t){return rows.map(r=>{const ids=[...r.input.candidates.map(c=>c.id),'abstain'],p=map.get(r.id);return {id:r.id,normal:decide(p.normal,ids,t),reversed:decide(p.reversed,ids,t)}})}
function errors(rows,refs,map,other,t){
 const result={requests:rows.length*2,correct:0,wrong:0,wrongHighConfidence:0,byType:{},byCategory:{},byLanguage:{},changes:other?{fixed:0,regressed:0,bothCorrect:0,bothWrong:0}:null};
 const refMap=new Map(refs.map(r=>[r.id,r]));
 const inc=(m,k)=>m[k]=(m[k]??0)+1;
 for(const row of rows){
  const ref=refMap.get(row.id),ids=[...row.input.candidates.map(c=>c.id),'abstain'];assert.ok(ref?.status==='ACCEPTED'&&ref.inputSha256===sha(JSON.stringify(row.input)),'REFERENCE_IDENTITY');
  for(const o of orders){
   const p=map.get(row.id)[o],choice=decide(p,ids,t),good=choice===ref.target;
   result.correct+=Number(good);
   if(other){const oldGood=decide(other.get(row.id)[o],ids,raw)===ref.target;inc(result.changes,oldGood?good?'bothCorrect':'regressed':good?'fixed':'bothWrong')}
   if(good)continue;
   result.wrong++;result.wrongHighConfidence+=Number(Math.max(...Object.values(p))>=.9);
   inc(result.byType,ref.target==='abstain'?'false_accept_ambiguous':choice==='abstain'?'false_abstain':'wrong_candidate');inc(result.byCategory,ref.category);inc(result.byLanguage,row.language);
  }
 }
 return result;
}
export function assessDevelopment({profileBytes,manifestBytes,policyBytes,calInputBytes,calReferenceBytes,valInputBytes,valReferenceBytes,calProbabilityBytes,valProbabilityBytes,baselineProfileBytes,baselineValidationBytes}){
 const profile=JSON.parse(profileBytes),manifest=JSON.parse(manifestBytes),policy=JSON.parse(policyBytes),cal=JSON.parse(calProbabilityBytes),val=JSON.parse(valProbabilityBytes);
 const vi=JSON.parse(valInputBytes),vr=JSON.parse(valReferenceBytes);
 assert.equal(sha(manifestBytes),profile.referenceSeal.manifestSha256,'MANIFEST_PIN');assert.equal(sha(policyBytes),profile.referenceSeal.policySha256,'POLICY_PIN');
 assert.deepEqual([...policy.contracts].sort(),profile.contracts.map(c=>c.id).sort(),'POLICY_SCOPE');
 for(const [path,bytes] of [['calibration/inputs.json',calInputBytes],['calibration/references.json',calReferenceBytes],['validation/inputs.json',valInputBytes],['validation/references.json',valReferenceBytes]])assert.equal(sha(bytes),manifest.files[path].sha256,'SEALED_'+path);
 assert.ok(cal.modelSha256===val.modelSha256&&cal.mode===val.mode,'MODEL_MODE_IDENTITY');
 const calibration=calibrateSealed(profileBytes,manifestBytes,calInputBytes,calReferenceBytes,calProbabilityBytes,policyBytes);
 const map=panelMap(vi,val,'validation',sha(profileBytes),sha(valInputBytes));let other=null;
 assert.equal(Boolean(baselineProfileBytes),Boolean(baselineValidationBytes),'BASELINE_PAIR');
 if(baselineProfileBytes){const b=JSON.parse(baselineValidationBytes),bp=JSON.parse(baselineProfileBytes);assert.ok(b.mode===val.mode&&bp.projectionRevision===profile.projectionRevision&&JSON.stringify(bp.contracts)===JSON.stringify(profile.contracts),'BASELINE_SCOPE');other=panelMap(vi,b,'validation',sha(baselineProfileBytes),sha(valInputBytes))}
 const contracts={};
 for(const c of profile.contracts){
  const rows=vi.filter(r=>r.input.decisionId===c.id),ids=new Set(rows.map(r=>r.id)),refs=vr.filter(r=>ids.has(r.id)),scope={...profile,contracts:[c]};
  const summarize=t=>summarizeDomain(scope,rows,refs,predictions(rows,map,t)).results[c.id];
  const rawMetrics=summarize(raw),threshold=calibration.contracts[c.id]?.threshold??null;
  const calibrated=threshold?summarize(threshold):null,failures=calibrated?rateFailures(calibrated,policy,profile.languages):null;
  contracts[c.id]={calibrationStatus:calibration.contracts[c.id].status,threshold,rawMetrics,rawErrors:errors(rows,refs,map,other,raw),calibratedMetrics:calibrated,validationRateFailures:failures,developmentStatus:!threshold?'NO_FEASIBLE_CALIBRATION':failures.length?'VALIDATION_RATES_NOT_MET':'DEVELOPMENT_RATES_MET_NOT_QUALIFIED'};
 }
 const ready=val.mode==='conditioned'&&Object.values(contracts).every(c=>c.developmentStatus==='DEVELOPMENT_RATES_MET_NOT_QUALIFIED')&&!val.trace.some(t=>Boolean(t.usage?.truncated)||Boolean(t.usage?.options))&&!cal.trace.some(t=>Boolean(t.usage?.truncated)||Boolean(t.usage?.options));
 return {schema:'dh-development-selection-screen/v1',status:ready?'DEVELOPMENT_SCREEN_PASS_NOT_QUALIFIED':'DEVELOPMENT_SCREEN_NOT_READY',quality:'NOT_QUALIFIED',independentTest:'NOT_RUN',businessEffects:'NOT_EVALUATED',scope:'Validation rate screen only, independent sample-count minima not applied; separate frozen independent prediction and business qualification still required.',modelSha256:val.modelSha256,profileSha256:sha(profileBytes),mode:val.mode,policySha256:sha(policyBytes),calibrationProbabilitySha256:sha(calProbabilityBytes),validationProbabilitySha256:sha(valProbabilityBytes),baselineValidationSha256:baselineValidationBytes?sha(baselineValidationBytes):null,calibration,contracts};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [p,m,q,ci,cr,vi,vr,cp,vp,out,bp,bv]=process.argv.slice(2);assert.ok(out);
 const keys=['profileBytes','manifestBytes','policyBytes','calInputBytes','calReferenceBytes','valInputBytes','valReferenceBytes','calProbabilityBytes','valProbabilityBytes'];
 const args=Object.fromEntries([p,m,q,ci,cr,vi,vr,cp,vp].map((v,i)=>[keys[i],readFileSync(v)]));
 if(bp&&bv){args.baselineProfileBytes=readFileSync(bp);args.baselineValidationBytes=readFileSync(bv)}
 const result=assessDevelopment(args);writeFileSync(out,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
 console.log(JSON.stringify({status:result.status,mode:result.mode,contracts:Object.fromEntries(Object.entries(result.contracts).map(([k,v])=>[k,{status:v.developmentStatus,errors:v.rawErrors,threshold:v.threshold,failures:v.validationRateFailures}]))}));
}
