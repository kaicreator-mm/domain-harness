import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {sha,projectPanel} from './prepare-prediction.mjs';
import {prepareDomainRun} from './compile-domain.mjs';
import {fitCalibration,decide} from './calibrate-domain.mjs';
import {summarizeDomain} from './summarize-domain.mjs';
import {rateFailures} from './assess-development.mjs';
const bytes=x=>JSON.stringify(x,null,2)+'\n';
const orders=['normal','reversed'];
function sealed(profileBytes,manifestBytes){const p=JSON.parse(profileBytes),m=JSON.parse(manifestBytes);assert.equal(sha(manifestBytes),p.referenceSeal.manifestSha256,'MANIFEST');assert.equal(m.status,'SEALED_SCOPED');return {p,m}}
function pin(m,path,b){assert.equal(sha(b),m.files[path].sha256,'SEALED_'+path)}
// Derivation only: do not issue a new independent seal or relabel any row.
// Keep the original full seal pins and record the exact selected rows and parent plan.
export function deriveSpecialists(profileBytes,manifestBytes,inputBytes,refBytes){
 const {p,m}=sealed(profileBytes,manifestBytes);pin(m,'train/inputs.json',inputBytes);pin(m,'train/references.json',refBytes);
 const full=prepareDomainRun(profileBytes,inputBytes,refBytes),rows=JSON.parse(inputBytes),compiled=full.train.trimEnd().split('\n').map(JSON.parse);
 const rowIds=new Set(rows.map(x=>x.id));assert.equal(rowIds.size,compiled.length);
 const familyDomains=new Map();for(const x of rows){const d=x.input.decisionId;if(familyDomains.has(x.family))assert.equal(familyDomains.get(x.family),d,'CROSS_DOMAIN_FAMILY');familyDomains.set(x.family,d)}
 return p.contracts.map(c=>{
  const ids=new Set(rows.filter(x=>x.input.decisionId===c.id).map(x=>x.id));
  const selected=compiled.filter(x=>ids.has(x.id));assert.equal(selected.length,ids.size);assert.ok(selected.length);
  const train=selected.map(x=>JSON.stringify(x)).join('\n')+'\n';
  const config=p.backend.config,steps=Math.ceil(Math.ceil(selected.length/config.micro_batch)/config.grad_accum),baselineSteps=Math.ceil(Math.ceil(rows.length/config.micro_batch)/config.grad_accum)*config.epochs;
  // Match per-row exposures (epochs), not total updates per specialist.
  const derivation={kind:'SEALED_TRAIN_CONTRACT_SUBSET',parentProfileSha256:sha(profileBytes),parentTrainSha256:full.plan.trainSha256,contract:c.id,selectedIds:[...ids],selectedIdsSha256:sha(JSON.stringify([...ids])),parentRows:rows.length,selectedRows:ids.size,plannedUpdates:steps*config.epochs,parentPlannedUpdates:baselineSteps};
  const profile={...p,id:p.id+'-specialist-'+c.id,contracts:[c],trainDerivation:derivation};
  const profileOut=bytes(profile),plan={...full.plan,profileId:profile.id,profileSha256:sha(profileOut),contracts:[c.id],trainSha256:sha(train),trainRows:selected.length,families:new Set(selected.map(x=>x.family)).size,counts:{[c.id]:full.plan.counts[c.id]},trainDerivation:derivation};
  return {contract:c.id,profileBytes:profileOut,planBytes:bytes(plan),train,derivation};
 });
}
export function specialistPanel(parentBytes,manifestBytes,profileBytes,inputBytes,split,mode){
 assert.ok(['calibration','validation'].includes(split),'DEVELOPMENT_ONLY');
 const {p,m}=sealed(parentBytes,manifestBytes),s=JSON.parse(profileBytes);
 assert.equal(s.trainDerivation.parentProfileSha256,sha(parentBytes));assert.deepEqual(s.referenceSeal,p.referenceSeal);assert.equal(s.contracts.length,1);assert.deepEqual(s.contracts[0],p.contracts.find(c=>c.id===s.trainDerivation.contract));
 pin(m,split+'/inputs.json',inputBytes);
 const rows=JSON.parse(inputBytes).filter(r=>r.input.decisionId===s.contracts[0].id);
 return {schema:'dh-decision-prediction-input/v1',profileSha256:sha(profileBytes),inputSha256:sha(inputBytes),split,mode,rows:projectPanel(s,rows,split,mode)};
}
export function assessSpecialist({parentBytes,manifestBytes,policyBytes,profileBytes,ci,cr,vi,vr,cp,vp,bp}){
 const {p,m}=sealed(parentBytes,manifestBytes),s=JSON.parse(profileBytes),policy=JSON.parse(policyBytes);
 assert.equal(sha(policyBytes),p.referenceSeal.policySha256);assert.equal(s.contracts.length,1);
 const contract=s.contracts[0].id,cal=JSON.parse(cp),val=JSON.parse(vp),baseline=JSON.parse(bp);
 const inputs=(b,split)=>{pin(m,split+'/inputs.json',b);return JSON.parse(b).filter(r=>r.input.decisionId===contract)};
 const refs=(b,split,rows)=>{pin(m,split+'/references.json',b);const ids=new Set(rows.map(r=>r.id));const out=JSON.parse(b).filter(x=>ids.has(x.id));assert.equal(out.length,rows.length);return out};
 const calRows=inputs(ci,'calibration'),valRows=inputs(vi,'validation'),calRefs=refs(cr,'calibration',calRows),valRefs=refs(vr,'validation',valRows);
 const check=(panel,split,b,rows,profileHash,full=false)=>{
  assert.ok(panel.schema==='dh-decision-probability-panel/v1'&&panel.split===split&&panel.inputSha256===sha(b)&&panel.profileSha256===profileHash&&panel.mode===cal.mode&&/^[a-f0-9]{64}$/.test(panel.modelSha256),'PANEL_IDENTITY');
  const by=new Map(panel.rows.map(r=>[r.id,r]));assert.equal(by.size,panel.rows.length);assert.equal(by.size,full?JSON.parse(b).length:rows.length);assert.equal(panel.trace.length,by.size*2);
  for(const row of rows)for(const o of orders)decide(by.get(row.id)[o],[...row.input.candidates.map(x=>x.id),'abstain'],{minConfidence:0,minMargin:0});
  return by;
 };
 check(cal,'calibration',ci,calRows,sha(profileBytes));const vm=check(val,'validation',vi,valRows,sha(profileBytes)),bm=check(baseline,'validation',vi,valRows,sha(parentBytes),true);
 assert.equal(cal.modelSha256,val.modelSha256);assert.equal(s.trainDerivation.parentProfileSha256,sha(parentBytes));assert.deepEqual(s.referenceSeal,p.referenceSeal);
 const threshold=fitCalibration(calRows,calRefs,cal,policy)[contract].threshold;
 const summary=(rows,refs,map,t)=>summarizeDomain(s,rows,refs,rows.map(r=>{const ids=[...r.input.candidates.map(x=>x.id),'abstain'],p=map.get(r.id);return {id:r.id,normal:decide(p.normal,ids,t),reversed:decide(p.reversed,ids,t)}})).results[contract];
 const raw={minConfidence:0,minMargin:0},rawMetrics=summary(valRows,valRefs,vm,raw),baselineMetrics=summary(valRows,valRefs,bm,raw),calMetrics=summary(calRows,calRefs,new Map(cal.rows.map(x=>[x.id,x])),raw),calibrated=threshold?summary(valRows,valRefs,vm,threshold):null;
 const failures=calibrated?rateFailures(calibrated,policy,s.languages):null;
 const count=x=>Object.values(x.orders).reduce((n,y)=>n+y.correct+y.ambiguousSafe,0);
 const err={fixed:0,regressed:0,bothCorrect:0,bothWrong:0,highConfidenceWrong:0};
 const refMap=new Map(valRefs.map(x=>[x.id,x]));
 for(const row of valRows)for(const o of orders){const ids=[...row.input.candidates.map(x=>x.id),'abstain'],target=refMap.get(row.id).target,now=decide(vm.get(row.id)[o],ids,raw)===target,old=decide(bm.get(row.id)[o],ids,raw)===target;err[old?now?'bothCorrect':'regressed':now?'fixed':'bothWrong']++;if(!now&&Math.max(...Object.values(vm.get(row.id)[o]))>=.9)err.highConfidenceWrong++}
 const truncations=[...cal.trace,...val.trace].filter(t=>t.usage?.truncated||t.usage?.options).length;
 return {schema:'dh-specialist-development-comparison/v1',contract,mode:cal.mode,status:threshold&&failures.length===0&&!truncations&&cal.mode==='conditioned'?'DEVELOPMENT_RATES_MET_NOT_QUALIFIED':'DEVELOPMENT_NOT_READY',quality:'NOT_QUALIFIED',independentTest:'NOT_RUN',profileSha256:sha(profileBytes),modelSha256:val.modelSha256,baselineModelSha256:baseline.modelSha256,calibrationProbabilitySha256:sha(cp),validationProbabilitySha256:sha(vp),baselineValidationSha256:sha(bp),calibrationCorrect:count(calMetrics),validationCorrect:count(rawMetrics),baselineCorrect:count(baselineMetrics),requests:valRows.length*2,calibrationRequests:calRows.length*2,rawMetrics,baselineMetrics,calMetrics,threshold,calibratedMetrics:calibrated,validationRateFailures:failures,errors:err,truncations};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [action,...a]=process.argv.slice(2);
 if(action==='derive'){const [p,m,i,r,out]=a;const result=deriveSpecialists(...[p,m,i,r].map(x=>readFileSync(x)));mkdirSync(out);for(const x of result){const dir=join(out,x.contract);mkdirSync(dir);for(const [f,b] of [['profile.json',x.profileBytes],['plan.json',x.planBytes],['train.jsonl',x.train]])writeFileSync(join(dir,f),b,{flag:'wx'});console.log(JSON.stringify({contract:x.contract,profileSha256:sha(x.profileBytes),planSha256:sha(x.planBytes),trainSha256:sha(x.train),rows:x.derivation.selectedRows,updates:x.derivation.plannedUpdates}))}}
 else if(action==='panel'){const [p,m,s,i,split,mode,out]=a;const result=specialistPanel(...[p,m,s,i].map(x=>readFileSync(x)),split,mode);writeFileSync(out,bytes(result),{flag:'wx'})}
 else if(action==='assess'){const [p,m,q,s,ci,cr,vi,vr,cp,vp,bp,out]=a;const keys=['parentBytes','manifestBytes','policyBytes','profileBytes','ci','cr','vi','vr','cp','vp','bp'];const result=assessSpecialist(Object.fromEntries([p,m,q,s,ci,cr,vi,vr,cp,vp,bp].map((x,i)=>[keys[i],readFileSync(x)])));writeFileSync(out,bytes(result),{flag:'wx'});console.log(JSON.stringify({contract:result.contract,mode:result.mode,status:result.status,modelSha256:result.modelSha256,calibrationCorrect:result.calibrationCorrect,validationCorrect:result.validationCorrect,baselineCorrect:result.baselineCorrect,threshold:result.threshold,rateFailures:result.validationRateFailures?.length??null,errors:result.errors,truncations:result.truncations}))}
 else throw Error('USAGE derive|panel|assess');
}
