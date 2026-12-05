import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {sha,preparePredictionPanel} from './prepare-prediction.mjs';
import {decide} from './calibrate-domain.mjs';
import {assessDevelopment} from './assess-development.mjs';
const bytes=x=>JSON.stringify(x,null,2)+'\n';
const orders=['normal','reversed'];
// Only replace redundant task description with static, contract-bound knowledge.
// No prediction, label, sample-specific rule, extra context or effect authorization.
export function withKnowledge(request,knowledge,contract){
 const state=JSON.parse(request.state);
 assert.equal(state.decisionId,contract);
 const rule=knowledge.contracts[contract];
 assert.ok(typeof rule?.guidance==='string'&&rule.guidance.length>0&&rule.guidance.length<=400,'DOMAIN_GUIDANCE');
 const next={...state,context:{...state.context,task:rule.guidance}};
 return {...request,state:JSON.stringify(next)};
}
export function prepareKnowledge({profileBytes,manifestBytes,knowledgeBytes,inputs}){
 const base=JSON.parse(profileBytes),manifest=JSON.parse(manifestBytes),knowledge=JSON.parse(knowledgeBytes);
 assert.equal(sha(manifestBytes),base.referenceSeal.manifestSha256);
 assert.equal(knowledge.schema,'dh-domain-decision-knowledge/v1');
 assert.deepEqual(Object.keys(knowledge.contracts).sort(),base.contracts.map(c=>c.id).sort());
 assert.deepEqual(Object.keys(inputs).sort(),['calibration','validation']);
 assert.ok(base.contracts.every(c=>c.contextKeys.includes('task')));
 const profile={...base,id:base.id+'-knowledge-v1',projectionRevision:'1-knowledge-task-v1',knowledgeProjection:{schema:'dh-domain-knowledge-projection/v1',baseProfileSha256:sha(profileBytes),knowledgeSha256:sha(knowledgeBytes),placement:'context.task',scope:'development-only, inference without retraining'}};
 const pb=bytes(profile),panels={};
 for(const [split,ib] of Object.entries(inputs)){
  assert.equal(sha(ib),manifest.files[split+'/inputs.json'].sha256);
  const old=preparePredictionPanel(profileBytes,manifestBytes,ib,split,'conditioned');
  const panel={...old,profileSha256:sha(pb),rows:old.rows.map(row=>{
   const c=JSON.parse(row.normal.state).decisionId;
   return {id:row.id,normal:withKnowledge(row.normal,knowledge,c),reversed:withKnowledge(row.reversed,knowledge,c)};
  })};
  for(let i=0;i<old.rows.length;i++)for(const order of orders){
   const a=old.rows[i][order],b=panel.rows[i][order],x=JSON.parse(a.state),y=JSON.parse(b.state);
   assert.deepEqual(b.questions,a.questions);assert.equal(x.decisionId,y.decisionId);assert.equal(x.goal,y.goal);
   const {task:at,...rest}=x.context,{task:bt,...next}=y.context;assert.deepEqual(next,rest);assert.equal(bt,knowledge.contracts[x.decisionId].guidance);
  }
  panels[split]=bytes(panel);
 }
 return {profileBytes:pb,panels};
}
// Explicit cross-projection comparison; never pretend the revisions match.
export function compareKnowledge(args){
 const {profileBytes,manifestBytes,policyBytes,calInputBytes,calReferenceBytes,valInputBytes,valReferenceBytes,calProbabilityBytes,valProbabilityBytes,baseProfileBytes,baseValProbabilityBytes,knowledgeBytes}=args;
 const profile=JSON.parse(profileBytes),base=JSON.parse(baseProfileBytes),v=JSON.parse(valProbabilityBytes),bv=JSON.parse(baseValProbabilityBytes);
 assert.equal(profile.knowledgeProjection.baseProfileSha256,sha(baseProfileBytes));assert.equal(profile.knowledgeProjection.knowledgeSha256,sha(knowledgeBytes));
 assert.notEqual(profile.projectionRevision,base.projectionRevision);assert.deepEqual(profile.contracts,base.contracts);
 assert.equal(v.modelSha256,bv.modelSha256,'SAME_CHECKPOINT');assert.equal(bv.profileSha256,sha(baseProfileBytes));assert.equal(bv.inputSha256,sha(valInputBytes));assert.equal(bv.mode,'conditioned');assert.equal(v.mode,bv.mode);assert.equal(bv.split,'validation');
 const result=assessDevelopment({profileBytes,manifestBytes,policyBytes,calInputBytes,calReferenceBytes,valInputBytes,valReferenceBytes,calProbabilityBytes,valProbabilityBytes});
 const rows=JSON.parse(valInputBytes),refs=new Map(JSON.parse(valReferenceBytes).map(x=>[x.id,x])),cur=new Map(v.rows.map(x=>[x.id,x])),prev=new Map(bv.rows.map(x=>[x.id,x]));
 assert.equal(cur.size,rows.length);assert.equal(prev.size,rows.length);const comparison={};
 for(const row of rows){
  const c=row.input.decisionId,ref=refs.get(row.id),p=cur.get(row.id),q=prev.get(row.id),ids=[...row.input.candidates.map(x=>x.id),'abstain'];assert.ok(ref&&p&&q);
  const out=comparison[c]??={fixed:0,regressed:0,bothCorrect:0,bothWrong:0,byCategory:{}};
  for(const order of orders){
   const t={minConfidence:0,minMargin:0},a=decide(p[order],ids,t)===ref.target,b=decide(q[order],ids,t)===ref.target,key=b?a?'bothCorrect':'regressed':a?'fixed':'bothWrong';
   out[key]++;const group=out.byCategory[ref.category]??={fixed:0,regressed:0,bothCorrect:0,bothWrong:0};group[key]++;
  }
 }
 return {...result,scope:'Development only; one fixed static domain knowledge projection, same checkpoint; not trained or independent qualification.',knowledgeSha256:sha(knowledgeBytes),baselineProfileSha256:sha(baseProfileBytes),baselineProjectionRevision:base.projectionRevision,projectionRevision:profile.projectionRevision,baselineValidationSha256:sha(baseValProbabilityBytes),crossProjectionRawComparison:comparison};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [action,...a]=process.argv.slice(2);
 if(action==='prepare'){
  const [p,m,k,ci,vi,out]=a;assert.ok(out);const result=prepareKnowledge({profileBytes:readFileSync(p),manifestBytes:readFileSync(m),knowledgeBytes:readFileSync(k),inputs:{calibration:readFileSync(ci),validation:readFileSync(vi)}});
  mkdirSync(out);writeFileSync(join(out,'profile.json'),result.profileBytes,{flag:'wx'});
  for(const [split,panel] of Object.entries(result.panels))writeFileSync(join(out,split+'-conditioned.json'),panel,{flag:'wx'});
  console.log(JSON.stringify({status:'KNOWLEDGE_PROJECTION_PREPARED',profileSha256:sha(result.profileBytes),requests:Object.values(result.panels).reduce((n,p)=>n+JSON.parse(p).rows.length*2,0)}));
 }else if(action==='assess'){
  const [p,m,q,ci,cr,vi,vr,cp,vp,bp,bv,k,out]=a;assert.ok(out);
  const keys=['profileBytes','manifestBytes','policyBytes','calInputBytes','calReferenceBytes','valInputBytes','valReferenceBytes','calProbabilityBytes','valProbabilityBytes','baseProfileBytes','baseValProbabilityBytes','knowledgeBytes'];
  const r=compareKnowledge(Object.fromEntries([p,m,q,ci,cr,vi,vr,cp,vp,bp,bv,k].map((f,i)=>[keys[i],readFileSync(f)])));
  writeFileSync(out,bytes(r),{flag:'wx'});console.log(JSON.stringify({status:r.status,comparison:r.crossProjectionRawComparison,contracts:Object.fromEntries(Object.entries(r.contracts).map(([c,v])=>[c,{status:v.developmentStatus,correct:v.rawErrors.correct,highConfidenceWrong:v.rawErrors.wrongHighConfidence,threshold:v.threshold,failures:v.validationRateFailures?.length??null}]))}));
 }else throw Error('USAGE prepare|assess');
}
