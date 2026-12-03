// Research preparation only. No training, model calls, business execution or oracle admission.
// node prepare-conditioned-probe.mjs asset-conditioned-seeds.json output.json
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync} from 'node:fs';
const [input,output]=process.argv.slice(2);
assert.ok(input&&output,'usage: input output');
const raw=readFileSync(input);
const blob=createHash('sha1').update('blob '+raw.length+'\0').update(raw).digest('hex');
assert.equal(blob,'6c2697505c2ee0156463f2f1ff63552899b3b94f','wrong pinned author illustration');
const corpus=JSON.parse(raw);
assert.equal(corpus.status,'AUTHOR_ILLUSTRATION_NOT_TRAINING_ADMITTED');
const stable=v=>Array.isArray(v)?'['+v.map(stable).join(',')+']':v&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+stable(v[k])).join(',')+'}':JSON.stringify(v);
const hash=v=>createHash('sha256').update(stable(v)).digest('hex');
const project=(row,conditioned,reversed)=>{
  // Explicit projection only, not arbitrary spreading of an evidence/training row.
  const m=row.modelInput;
  const choices=m.candidates.map(c=>({id:c.id,meaning:c.meaning})).sort((a,b)=>a.id.localeCompare(b.id,'en'));
  if(reversed)choices.reverse();
  const state={utterance:m.utterance,...(conditioned?{priorVisibleMessages:m.priorVisibleMessages,workflowState:m.workflowState,assets:m.assets}:{})};
  return {state:JSON.stringify(state),questions:{choice:{type:'choice',instructions:m.goal,criteria:Object.fromEntries(choices.map(c=>[c.id,c.meaning]))}}};
};
const ids=new Set(),requests=[],labels=[],controls=[],families=new Map();
for(const row of corpus.rows){
  assert.ok(!ids.has(row.id));ids.add(row.id);
  assert.equal(row.trainingAdmission,'NO');assert.equal(row.validationStatus,'NOT_INDEPENDENTLY_VALIDATED');
  const def=corpus.definitions[row.contract];assert.ok(def);
  assert.equal(row.modelInput.goal,def.goal);assert.deepEqual(row.modelInput.assets,def.assets);
  assert.deepEqual([...row.modelInput.candidates].sort((a,b)=>a.id.localeCompare(b.id,'en')),[...def.candidates].sort((a,b)=>a.id.localeCompare(b.id,'en')));
  assert.ok(def.candidates.some(c=>c.id===row.target.candidateId));
  assert.ok(row.sourceRefs.every(x=>corpus.sources.some(s=>s.id===x)));
  if(row.kind==='deterministic_control'){
    // No inference request for current fact/explicit command controls. Distinguish
    // workflow ASK/UNKNOWN from a model's own abstain, even if the old illustration used that label.
    const expectedPath=({ 'catalog-explicit':'NATIVE_PREVIEW','catalog-missing':'ASK_MISSING_FACT','workshop-explicit':'NATIVE_CURRENT','workshop-missing':'UNKNOWN_CURRENT_CALENDAR' })[row.family];
    assert.ok(expectedPath);
    controls.push({id:row.id,contract:row.contract,expectedPath,modelCallsExpected:0,observed:false});
    continue;
  }
  assert.equal(row.kind,'semantic_candidate');
  const group=families.get(row.family)??[];group.push(row);families.set(row.family,group);
  for(const conditioned of [false,true])for(const reversed of [false,true]){
    const id=row.id+'/'+(conditioned?'conditioned':'utterance-only')+'/'+(reversed?'reversed':'canonical');
    const request=project(row,conditioned,reversed);
    requests.push({id,contract:row.contract,request,requestDigest:hash(request)});
    labels.push({id,family:row.family,candidateId:row.target.candidateId,validation:'AUTHOR_ILLUSTRATION_ONLY'});
  }
}
const contrasts=[];
for(const [family,pair] of families){
  assert.equal(pair.length,2);
  assert.notEqual(pair[0].target.candidateId,pair[1].target.candidateId);
  for(const reversed of [false,true]){
    assert.deepEqual(project(pair[0],false,reversed),project(pair[1],false,reversed));
    assert.notDeepEqual(project(pair[0],true,reversed),project(pair[1],true,reversed));
  }
  contrasts.push({family,contract:pair[0].contract,rows:2,utteranceOnlyCollision:true,conditionedInputsDistinct:true});
}
assert.equal(requests.length,32);assert.equal(labels.length,32);assert.equal(controls.length,4);assert.equal(contrasts.length,4);
const result={status:'INPUT_PROJECTION_PASS_NOT_MODEL_OR_BUSINESS_QUALIFICATION',sourceBlob:blob,requests,labels,controls,contrasts,summary:{semanticRows:8,modelRequestsPrepared:requests.length,deterministicControls:4,conflictingUtteranceOnlyFamilies:contrasts.length,maxDeterministicUtteranceOnlyAccuracyOnTheseIllustrations:0.5,modelCalls:0,trainingAdmission:'NO'},limits:['Author-designed contrasts, not independent data or population accuracy bound','Projection checks are structural, not model quality or semantic label verification','Controls are expected workflow paths, not actual observed executions','Runner must transmit only request, never labels/metadata; question/criteria adapter still requires actual inference validation']};
writeFileSync(output,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify(result.summary));
