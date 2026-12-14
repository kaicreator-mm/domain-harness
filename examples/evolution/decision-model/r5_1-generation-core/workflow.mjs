// Common ordinary SDK workflow; existing runtime, explicit native guard, technical only.
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {loadModel,predict} from '../r5_1-training/tabular_runtime.mjs';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
const hash=b=>createHash('sha256').update(b).digest('hex'),need=(x,m)=>{if(!x)throw Error(m)};
export async function runGenerated({request,configPath,receiptPath,modelPath,visible,executeNative}){
 const b=readFileSync(configPath),rb=readFileSync(receiptPath),c=JSON.parse(b),r=JSON.parse(rb);
 need(request.mode==='TECHNICAL_ONLY'&&request.configSha256===hash(b)&&request.receiptSha256===hash(rb)&&r.configSha256===hash(b)&&r.scopeId===c.scopeId&&request.scopeId===c.scopeId&&r.status==='ACTUAL_TECHNICAL_ONLY'&&r.candidateDigest===request.candidateDigest,'identity');
 const reg=JSON.parse(readFileSync(new URL('./registry.json',import.meta.url))).recipes[c.recipe],m=loadModel(modelPath,r.candidateDigest);
 const ac=c.actions,acts=[ac.continue,ac.intervene,ac.ask],fields=reg.objective==='binary-outcome'?c.fields:c.fields.concat(acts.map(k=>'action_'+k));
 need(r.recipe===c.recipe&&m.config.route===reg.route&&m.config.objective===reg.objective&&m.config.seed===reg.seed&&JSON.stringify(fields)===JSON.stringify(m.config.features),'recipe');
 for(const f of ['registry.json','config-schema.json','workflow.mjs'])need(hash(readFileSync(new URL('./'+f,import.meta.url)))===r.commonIdentity[f],'common identity');
 need(hash(readFileSync(new URL('../r5_1-training/tabular_runtime.mjs',import.meta.url)))===r.commonIdentity['tabular_runtime.mjs'],'runtime');
 need(typeof executeNative==='function','native executor');
 const s=Object.fromEntries(c.fields.map(k=>{need(typeof visible[k]==='number'&&Number.isFinite(visible[k])&&visible[k]>=0&&visible[k]<=1,'visible');return [k,visible[k]]}));
 for(const k of Object.values(c.flags)){need(typeof visible[k]==='boolean','native flag');s[k]=visible[k]}
 const mask=s[c.flags.force]?[s[c.flags.available]?ac.intervene:ac.ask]:[ac.continue,...(s[c.flags.available]?[ac.intervene]:[]),ac.ask];
 const run=await new StandardWorkflowSession({maxCalls:6,maxSteps:12,maxDepth:2}).run(async root=>{
  let action,origin,scores;
  if(mask.length===1){action=mask[0];origin='NATIVE_FORCED';scores={[action]:0}}
  else{
   const x=c.fields.map(k=>s[k]);const p=await root.invokeOutcome(()=>({status:'COMPLETE',value:reg.objective==='binary-outcome'?Object.fromEntries(mask.map(k=>[k,k===ac.continue?predict(m,x)*c.costs.adverse:k===ac.intervene?c.costs.intervene:c.costs.ask])):Object.fromEntries(mask.map(k=>[k,predict(m,x.concat(acts.map(a=>Number(a===k))))]))}));need(p.status==='COMPLETE','prediction');scores=p.value;need(mask.every(k=>Number.isFinite(scores[k])),'score');const min=Math.min(...mask.map(k=>scores[k]));action=mask.filter(k=>scores[k]-min<=1e-9).sort()[0];origin='MODEL'
  }
  need(mask.includes(action),'mask');const n=await root.invokeOutcome(async()=>({status:'COMPLETE',value:await executeNative(structuredClone(s),action)}));need(n.status==='COMPLETE'&&n.value?.action===action&&n.value.effects===0&&Number.isFinite(n.value.loss)&&n.value.loss>=0,'native return');
  return {status:'COMPLETE',value:{runId:root.runId,workflowScopeId:root.scopeId,action,origin,scores,legal:mask,nativeResult:n.value,resultDigest:hash(JSON.stringify(n.value)),qualification:'NOT_QUALIFIED'}};
 });need(run.status==='COMPLETE','workflow');return run.value;
}
