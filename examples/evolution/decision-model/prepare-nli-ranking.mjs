import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {sha,preparePredictionPanel} from './prepare-prediction.mjs';
import {prepareDomainRun} from './compile-domain.mjs';
const [p,m,i,r,s,runner,projection,out,cal,val]=process.argv.slice(2);assert.ok(val);
const pb=readFileSync(p),mb=readFileSync(m),ib=readFileSync(i),rb=readFileSync(r),profile=JSON.parse(pb),base=prepareDomainRun(pb,ib,rb);
assert.equal(sha(mb),profile.referenceSeal.manifestSha256);assert.equal(base.plan.trainRows,126);
const source=JSON.parse(readFileSync(s));assert.equal(source.modelSha256,'20877fdcb8cc0136b80254323a093f7da4c3f62aecce42bc973185114f9f46db');
const next={...profile,id:profile.id+'-nli-ranking',backend:{kind:'mdeberta-nli-ranking',source,runnerSha256:sha(readFileSync(runner)),projectionSha256:sha(readFileSync(projection)),config:{epochs:5,micro_batch:1,grad_accum:4,max_len:512,seed:110,lr:.00002,weight_decay:.01,grad_clip:1,amp:false,gradient_checkpointing:true}}};
const b=JSON.stringify(next,null,2)+'\n',run=prepareDomainRun(b,ib,rb);assert.equal(run.train,base.train);mkdirSync(out);
for(const [f,v] of [['profile.json',b],['plan.json',JSON.stringify(run.plan,null,2)+'\n'],['train.jsonl',run.train]])writeFileSync(join(out,f),v,{flag:'wx'});
for(const [split,input] of [['calibration',cal],['validation',val]])for(const mode of ['conditioned','unconditioned']){
 const bytes=readFileSync(input),panel=preparePredictionPanel(b,mb,bytes,split,mode),old=preparePredictionPanel(pb,mb,bytes,split,mode);assert.deepEqual(panel.rows,old.rows);writeFileSync(join(out,split+'-'+mode+'.json'),JSON.stringify(panel,null,2)+'\n',{flag:'wx'});
}
console.log(JSON.stringify({profileSha256:sha(b),planSha256:sha(readFileSync(join(out,'plan.json'))),trainSha256:run.plan.trainSha256,updates:160}));
