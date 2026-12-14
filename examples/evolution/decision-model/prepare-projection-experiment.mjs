import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {sha,preparePredictionPanel} from './prepare-prediction.mjs';
const json=x=>JSON.stringify(x,null,2)+'\n';
// Pre-test-only controlled ablation: change ONE factor; never create a gold
// feature or use independent-test rows. An improved experiment is not an
// adopted projection or proof of the same training/serving distribution.
export function prepareProjectionExperiment(profileBytes,manifestBytes,inputBytes,split,spec){
 assert.ok(['calibration','validation'].includes(split),'DEVELOPMENT_ONLY');
 assert.ok(spec.schema==='dh-domain-projection-experiment/v1'&&typeof spec.id==='string'&&spec.id&&['dialog-first','instruction-suffix'].includes(spec.kind),'EXPERIMENT_SPEC');
 const original=JSON.parse(profileBytes);
 const panel=preparePredictionPanel(profileBytes,manifestBytes,inputBytes,split,'conditioned');
 const profile={...original,id:original.id+'-'+spec.id,projectionRevision:'experimental-'+spec.id,experiment:{spec,sourceProfileSha256:sha(profileBytes),scope:'PRETEST_ONLY_NOT_ADOPTED'}};
 const contractIds=original.contracts.map(c=>c.id);
 if(spec.kind==='instruction-suffix')assert.deepEqual(Object.keys(spec.suffixes).sort(),contractIds.sort(),'INSTRUCTION_CONTRACT_SCOPE');
 const rows=panel.rows.map(row=>{
  const transform=req=>{
   const state=JSON.parse(req.state);
   if(spec.kind==='dialog-first'){
    const c=state.context;
    assert.ok(Object.hasOwn(c,'utterance'),'UTTERANCE');
    const {utterance,visiblePriorTurn,...facts}=c;
    return {...req,state:JSON.stringify({decisionId:state.decisionId,goal:state.goal,context:{...(visiblePriorTurn!==undefined?{visiblePriorTurn}:{}),utterance,...facts}})};
   }
   const suffix=spec.suffixes[state.decisionId];
   assert.ok(typeof suffix==='string'&&suffix.trim(),'INSTRUCTION_SUFFIX');
   return {...req,questions:{choice:{...req.questions.choice,instructions:req.questions.choice.instructions+' '+suffix}}};
  };
  return {id:row.id,normal:transform(row.normal),reversed:transform(row.reversed)};
 });
 const bytes=json(profile);
 return {profileBytes:bytes,panel:{...panel,profileSha256:sha(bytes),rows,projectionExperiment:spec.id,originalProfileSha256:sha(profileBytes),scope:'PRETEST_ONLY_NOT_ADOPTED'}};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [p,m,i,s,specPath,out]=process.argv.slice(2);
 assert.ok(out);
 const result=prepareProjectionExperiment(readFileSync(p),readFileSync(m),readFileSync(i),s,JSON.parse(readFileSync(specPath)));
 mkdirSync(out,{recursive:true});
 const profile=join(out,'profile.json');
 try{writeFileSync(profile,result.profileBytes,{flag:'wx'})}catch(e){if(e.code!=='EEXIST')throw e;assert.equal(readFileSync(profile,'utf8'),result.profileBytes)}
 writeFileSync(join(out,s+'.json'),json(result.panel),{flag:'wx'});
 console.log(JSON.stringify({status:'PROJECTION_EXPERIMENT_PREPARED',split:s,id:result.panel.projectionExperiment,rows:result.panel.rows.length,profileSha256:result.panel.profileSha256}));
}
