import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {sha,preparePredictionPanel} from './prepare-prediction.mjs';
import {prepareDomainRun} from './compile-domain.mjs';
const [p,m,i,r,mod,out,cal,val]=process.argv.slice(2);assert.ok(val);
const pb=readFileSync(p),mb=readFileSync(m),ib=readFileSync(i),rb=readFileSync(r),profile=JSON.parse(pb),original=prepareDomainRun(pb,ib,rb);
assert.equal(sha(mb),profile.referenceSeal.manifestSha256);assert.equal(original.plan.trainRows,126);
const moduleSha256=sha(readFileSync(mod));mkdirSync(out);
for(const [name,weight] of [['paired-ce',0],['paired-contrast',.25]]){
 const dir=join(out,name);mkdirSync(dir);
 const next={...profile,id:profile.id+'-'+name,backend:{...profile.backend,familyContrast:{schema:'dh-family-contrast/v1',weight,margin:1,moduleSha256,batching:'same-utterance-disjoint-family-pairs-v1'}},familyComparison:{parentProfileSha256:sha(pb),parentTrainSha256:original.plan.trainSha256}};
 const b=JSON.stringify(next,null,2)+'\n',run=prepareDomainRun(b,ib,rb);assert.equal(run.train,original.train);
 for(const [f,v] of [['profile.json',b],['plan.json',JSON.stringify(run.plan,null,2)+'\n'],['train.jsonl',run.train]])writeFileSync(join(dir,f),v,{flag:'wx'});
 for(const [split,input] of [['calibration',cal],['validation',val]])for(const mode of ['conditioned','unconditioned']){
  const inputBytes=readFileSync(input),panel=preparePredictionPanel(b,mb,inputBytes,split,mode),base=preparePredictionPanel(pb,mb,inputBytes,split,mode);assert.deepEqual(panel.rows,base.rows);
  writeFileSync(join(dir,split+'-'+mode+'.json'),JSON.stringify(panel,null,2)+'\n',{flag:'wx'});
 }
 console.log(JSON.stringify({name,weight,profileSha256:sha(b),planSha256:sha(readFileSync(join(dir,'plan.json'))),trainSha256:run.plan.trainSha256,updates:160,moduleSha256}));
}
