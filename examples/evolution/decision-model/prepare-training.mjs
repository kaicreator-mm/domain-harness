import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync} from 'node:fs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const ids=['catalog.preview-intent','workshop.schedule-goal'];
const splits=['train','calibration','validation','independent-test'];
// Intake of separately authored references. Do not infer labels from actual model choices or terminal states.
export function prepare(rows,references,split){
 assert.ok(splits.includes(split));const refs=new Map(),groups=new Map(),stateIds=new Set();
 for(const r of references){assert.ok(!refs.has(r.id));refs.set(r.id,r);}
 const outputs=[],semanticStates=new Map();
 for(const row of rows){
  assert.ok(splits.includes(row.split)&&typeof row.family==='string'&&row.family.length>0&&typeof row.sourceGroup==='string'&&row.sourceGroup.length>0);
  for(const [kind,value] of [['family',row.family],['source',row.sourceGroup]]){
   const key=kind+':'+value;assert.ok(!groups.has(key)||groups.get(key)===row.split,'SPLIT_LEAKAGE');groups.set(key,row.split);
  }
  assert.ok(!stateIds.has(row.id),'DUPLICATE_STATE');stateIds.add(row.id);
  const p=row.input;
  const canonical=v=>Array.isArray(v)?v.map(canonical):v&&typeof v==="object"?Object.fromEntries(Object.keys(v).sort().map(k=>[k,canonical(v[k])])):v;
  const projectionId=sha(JSON.stringify(canonical({...p,candidates:[...p.candidates].sort((a,b)=>a.id.localeCompare(b.id,"en"))})));
  assert.ok(!semanticStates.has(projectionId),"DUPLICATE_SEMANTIC_STATE");semanticStates.set(projectionId,row.split);
  if(row.split!==split)continue;
  assert.deepEqual(Object.keys(p).sort(),['candidates','context','decisionId','goal']);
  assert.ok(ids.includes(p.decisionId)&&typeof p.goal==='string'&&p.goal.length>0&&p.context&&typeof p.context==='object');
  const fields=p.decisionId==='catalog.preview-intent'?['request','task','utterance','visiblePriorTurn']:['currentPolicy','scenarioOptions','task','utterance','visiblePriorTurn'];
  assert.ok(Object.keys(p.context).every(k=>fields.includes(k))&&typeof p.context.utterance==='string');
  // Strict contract for input shape: no copied post-outcome fields in nested values.
  function noLeak(v){if(v&&typeof v==='object')for(const [k,z] of Object.entries(v)){assert.ok(!['label','expected','target','outcome','terminal','feedback','originalChoice','domainValidation','evidenceDigest','correct','modelOutput'].includes(k),'POST_OUTCOME_INPUT');noLeak(z);}}
  noLeak(p);
  assert.ok(Array.isArray(p.candidates)&&p.candidates.length>=2&&p.candidates.every(c=>Object.keys(c).sort().join(',')==='definition,id'&&typeof c.id==='string'&&typeof c.definition==='string'&&c.id!=='abstain'));
  const choices=Object.fromEntries(p.candidates.map(c=>[c.id,c.definition]));
  assert.equal(Object.keys(choices).length,p.candidates.length);
  choices.abstain='The visible request and context do not establish a unique eligible intent. Ask or defer.';
  const ref=refs.get(row.id);
  assert.ok(ref&&ref.status==='ACCEPTED'&&ref.inputSha256===sha(JSON.stringify(p))&&typeof ref.referenceId==='string'&&ref.referenceId.length>0&&typeof ref.reason==='string'&&ref.reason.length>0,'REFERENCE_REQUIRED');
  assert.ok(Object.hasOwn(choices,ref.target),'TARGET_NOT_ELIGIBLE');
  outputs.push({id:row.id,family:row.family,sourceGroup:row.sourceGroup,state:JSON.stringify({decisionId:p.decisionId,goal:p.goal,context:p.context}),questions:{choice:{type:'choice',instructions:p.goal,criteria:choices}},expected:{choice:ref.target}});
 }
 return outputs;
}
if(process.argv[2]){
 const [data,ref,split,out]=process.argv.slice(2);
 assert.ok(split==='train'||split==='calibration','EVALUATION_INPUTS_REQUIRE_SEPARATE_RUNNER');
 const rows=prepare(JSON.parse(readFileSync(data)),JSON.parse(readFileSync(ref)),split);
 assert.ok(rows.length>0);
 writeFileSync(out,rows.map(x=>JSON.stringify(x)).join('\n')+'\n',{flag:'wx'});
 console.log(JSON.stringify({status:'PREPARED_REFERENCE_BOUND_SPLIT',split,count:rows.length}));
}
