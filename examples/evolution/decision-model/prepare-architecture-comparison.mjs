import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {sha,preparePredictionPanel} from './prepare-prediction.mjs';
import {prepareDomainRun} from './compile-domain.mjs';
const [p,m,i,r,adapter,out,cal,val]=process.argv.slice(2);assert.ok(val);
const pb=readFileSync(p),mb=readFileSync(m),ib=readFileSync(i),rb=readFileSync(r),profile=JSON.parse(pb),original=prepareDomainRun(pb,ib,rb);
assert.equal(sha(mb),profile.referenceSeal.manifestSha256);
const config=profile.backend.config;assert.equal(config.epochs,6);assert.equal(original.plan.trainRows,114);assert.equal(config.amp,false);assert.equal(config.freeze_encoder,false);
const adapterSha256=sha(readFileSync(adapter));mkdirSync(out);
for(const [name,kind,depth] of [['depth1','native',1],['ngram','ngram',1],['unigram','unigram-control',1],['loop2','native',2]]){
 const d=join(out,name);mkdirSync(d);
 const next={...profile,id:profile.id+'-arch-'+name,backend:{...profile.backend,architecture:{schema:'dh-laya-architecture/v2',kind,depth,seed:config.seed,adapterSha256}},architectureComparison:{parentProfileSha256:sha(pb),parentTrainSha256:original.plan.trainSha256,matchedTraining:true,representation:'dh-architecture-fp32-delta'}};
 const b=JSON.stringify(next,null,2)+'\n',run=prepareDomainRun(b,ib,rb);assert.equal(run.train,original.train);
 for(const [f,v] of [['profile.json',b],['plan.json',JSON.stringify(run.plan,null,2)+'\n'],['train.jsonl',run.train]])writeFileSync(join(d,f),v,{flag:'wx'});
 for(const [split,input] of [['calibration',cal],['validation',val]])for(const mode of ['conditioned','unconditioned']){
  const bytes=readFileSync(input),panel=preparePredictionPanel(b,mb,bytes,split,mode),base=preparePredictionPanel(pb,mb,bytes,split,mode);assert.deepEqual(panel.rows,base.rows);
  writeFileSync(join(d,split+'-'+mode+'.json'),JSON.stringify(panel,null,2)+'\n',{flag:'wx'});
 }
 console.log(JSON.stringify({name,kind,depth,profileSha256:sha(b),planSha256:sha(readFileSync(join(d,'plan.json'))),trainSha256:run.plan.trainSha256,updates:174,adapterSha256}));
}
