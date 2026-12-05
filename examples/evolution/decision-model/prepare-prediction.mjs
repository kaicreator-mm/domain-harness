import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
export const sha=b=>createHash('sha256').update(b).digest('hex');
export function projectPanel(profile,rows,split,mode){
 assert.ok(['calibration','validation','independent-test'].includes(split),'PREDICTION_PARTITION');
 assert.ok(['conditioned','unconditioned'].includes(mode),'CONDITIONING');
 const contracts=new Map(profile.contracts.map(c=>[c.id,c])), seen=new Set();
 const forbidden=new Set(['label','expected','target','outcome','terminal','feedback','originalChoice','domainValidation','evidenceDigest','correct','modelOutput']);
 const noLeak=v=>{if(v&&typeof v==='object')for(const [k,x] of Object.entries(v)){assert.ok(!forbidden.has(k),'POST_OUTCOME_INPUT');noLeak(x)}};
 const req=(p,candidates,context)=>({state:JSON.stringify({decisionId:p.decisionId,goal:p.goal,context}),questions:{choice:{type:'choice',instructions:p.goal,criteria:Object.fromEntries([...candidates.map(c=>[c.id,c.definition]),['abstain',profile.abstainDefinition]])}}});
 assert.ok(rows.length>0);
 return rows.map(row=>{
  const p=row.input,c=contracts.get(p?.decisionId);
  assert.ok(row.split===split&&typeof row.id==='string'&&row.id&&!seen.has(row.id),'ROW_IDENTITY');
  seen.add(row.id);
  assert.ok(c&&Object.keys(p).sort().join(',')==='candidates,context,decisionId,goal'&&typeof p.goal==='string'&&p.goal&&p.context&&typeof p.context==='object'&&!Array.isArray(p.context),'INPUT_CONTRACT');
  assert.ok(Object.keys(p.context).every(k=>c.contextKeys.includes(k))&&c.requiredContextKeys.every(k=>Object.hasOwn(p.context,k)),'CONTEXT_CONTRACT');
  noLeak(p);
  assert.ok(Array.isArray(p.candidates)&&p.candidates.length>=2&&new Set(p.candidates.map(x=>x.id)).size===p.candidates.length&&p.candidates.every(x=>Object.keys(x).sort().join(',')==='definition,id'&&typeof x.definition==='string'&&x.definition&&c.candidateIds.includes(x.id))&&(c.candidateMode==='eligible-subset'||p.candidates.length===c.candidateIds.length),'CANDIDATES');
  // Ablation retains only the user utterance for these domains. Domain profiles
  // with other primary observations must explicitly select their ablation fields.
  const keys=c.unconditionedContextKeys??['utterance'];
  assert.ok(keys.length>0&&keys.every(k=>c.contextKeys.includes(k)&&Object.hasOwn(p.context,k)),'ABLATION_FIELDS');
  const context=mode==='conditioned'?p.context:Object.fromEntries(keys.map(k=>[k,p.context[k]]));
  return {id:row.id,normal:req(p,p.candidates,context),reversed:req(p,[...p.candidates].reverse(),context)};
 });
}
export function preparePredictionPanel(profileBytes,manifestBytes,inputBytes,split,mode){
 const p=JSON.parse(profileBytes),m=JSON.parse(manifestBytes),rows=JSON.parse(inputBytes);
 assert.equal(sha(manifestBytes),p.referenceSeal.manifestSha256,'SEALED_MANIFEST');
 assert.equal(sha(inputBytes),m.files[split+'/inputs.json'].sha256,'SEALED_INPUT');
 return {schema:'dh-decision-prediction-input/v1',profileSha256:sha(profileBytes),inputSha256:sha(inputBytes),split,mode,rows:projectPanel(p,rows,split,mode)};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [profile,manifest,input,split,mode,out]=process.argv.slice(2);
 assert.ok(profile&&manifest&&input&&split&&mode&&out);
 const result=preparePredictionPanel(readFileSync(profile),readFileSync(manifest),readFileSync(input),split,mode);
 writeFileSync(out,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
 console.log(JSON.stringify({status:'LABEL_FREE_PANEL_PREPARED',split,mode,rows:result.rows.length,inputSha256:result.inputSha256}));
}
