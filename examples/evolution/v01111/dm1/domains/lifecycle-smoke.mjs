import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {CandidateAssetElement} from '@kaicreator/dh-ext-asset';
import {load,consume,control,metric,fit,dig,freeze,data} from './evaluate.mjs';
const [,output='lifecycle-result.json',lifecyclePath='./lifecycle.mjs']=process.argv.slice(2);
const {EvolutionLifecycle}=await import(pathToFileURL(resolve(lifecyclePath)).href);
const sha=b=>createHash('sha256').update(b).digest('hex');
const evaluation=JSON.parse(readFileSync('evaluation.json')),evalHash=sha(readFileSync('evaluation.json'));
assert.equal(evalHash,'ce527d6660bc8bf2c267243dc6ad3a906fc96134f4283a7e2d9866274afbdbad');
const ok=value=>({status:'COMPLETE',value}),reject=code=>({status:'REJECT',reason:{code,message:code}});
const unwrap=x=>{assert.equal(x.status,'COMPLETE',JSON.stringify(x));return x.value;};
async function run(kind,scope){
 const p=freeze.scopePlan.find(x=>x.scope===scope),e=evaluation.results.find(x=>x.scope===scope),d=data[scope];
 assert(e.gain>0&&e.metrics.candidate.illegal===0);assert.equal(dig(d.future),p.data.future.digest);
 const models={old:load(p.old),candidate:load(p.candidate)},w=fit(scope,d.fit);
 const dir=await mkdtemp(join(tmpdir(),'dh-me04-'+kind+'-')),rootContract='dm1-'+scope+'/research-v1',assetDirectory=join(dir,'assets'),feedbackDirectory=join(dir,'feedback');
 const assets=new CandidateAssetElement(assetDirectory,rootContract),feedback=new CandidateAssetElement(feedbackDirectory,rootContract);
 const current=()=>sha(readFileSync('freeze.json'))===evaluation.freezeSha256&&sha(readFileSync('evaluation.json'))===evalHash;
 const lifecycle=new EvolutionLifecycle({assetDirectory,feedbackDirectory,rootContract,current,admitScope:p=>p.scopeRef===scope&&p.opportunity.evalHash===evalHash&&p.opportunity.gain>0});
 const content=mode=>({scope,mode,model:models[mode].identity,evalHash,authority:'NONE'});
 const baseline=await assets.store({id:scope,revision:'old-24',rootContract,sourceRef:evalHash,content:content('old')});
 const initial={activeRef:baseline,baselineRef:baseline};
 try{
  const prepared=unwrap(await lifecycle.prepare({kind,scopeRef:scope,revision:'frozen-public-v1',input:{scope,evalHash},read:x=>ok({scope:x.scope,evalHash:x.evalHash,metrics:e.metrics}),analyze:x=>ok({scope:x.scope,evalHash:x.evalHash,gain:x.metrics.old.meanRegret-x.metrics.candidate.meanRegret,old:models.old.identity.artifactSha256,candidate:models.candidate.identity.artifactSha256}),verify:x=>ok(x.gain>0&&x.old!==x.candidate&&e.metrics.candidate.illegal===0)}));
  const verifyAsset=a=>a.id===scope&&a.revision==='candidate-48'&&dig(a.content)===dig(content('candidate'))?ok({validationRef:dig({scope,evalHash,content:a.content})}):reject('MODEL_ASSET_INCOMPATIBLE');
  const stagedBad=unwrap(await lifecycle.stage(prepared,p=>ok({id:scope,revision:'candidate-48',rootContract,sourceRef:p.sourceRef,content:{...content('candidate'),model:{...models.candidate.identity,artifactSha256:'0'.repeat(64)}}})));
  const bad=await lifecycle.select(prepared,stagedBad,initial,verifyAsset,()=>true);assert.equal(bad.status,'REJECT');
  const staged=unwrap(await lifecycle.stage(prepared,p=>ok({id:scope,revision:'candidate-48',rootContract,sourceRef:p.sourceRef,content:content('candidate')})));
  const denied=await lifecycle.select(prepared,staged,initial,verifyAsset,()=>false);assert.equal(denied.status,'REJECT');
  const chosen=unwrap(await lifecycle.select(prepared,staged,initial,verifyAsset,(ref,v)=>ref===staged.candidateRef&&typeof v==='string'&&v.length===64));assert.notEqual(chosen.activeRef,baseline);
  const execute=async(asset,v)=>{const mode=asset.content.mode;assert.equal(dig(asset.content),dig(content(mode)));return ok({mode,model:models[mode].identity.artifactSha256,inputRef:dig(v),action:await consume(scope,models[mode],v)});};
  const verify=(asset,v,out)=>ok(out.inputRef===dig(v)&&out.mode===asset.content.mode&&out.model===asset.content.model.artifactSha256&&v.legal.includes(out.action));
  const rows=[],observations=[];
  for(const {visible:v,reference:r} of d.future){
   const a=await lifecycle.consume(initial,v,execute,verify),b=await lifecycle.consume(chosen,v,execute,verify);assert(a.entered&&b.entered);assert.notEqual(a.runRef,b.runRef);
   rows.push({id:v.id,family:v.family,legal:v.legal,loss:r.expectedLoss,old:unwrap(a.outcome).action,candidate:unwrap(b.outcome).action,dm0:control(scope,w,v)});
   observations.push({a,b,v});
  }
  const metrics=Object.fromEntries(['old','candidate','dm0'].map(k=>[k,metric(rows,k)]));
  const opt=(r,k)=>Math.abs(r.loss[r[k]]-Math.min(...Object.values(r.loss)))<1e-9;
  const gain=rows.filter(r=>!opt(r,'old')&&opt(r,'candidate')).length,loss=rows.filter(r=>opt(r,'old')&&!opt(r,'candidate')).length;
  const improved=metrics.old.meanRegret-metrics.candidate.meanRegret,positive=improved>0&&gain>0&&metrics.candidate.illegal===0;
  const ix=rows.findIndex(r=>!opt(r,'old')&&opt(r,'candidate')),i=ix<0?0:ix,{a,b,v}=observations[i];
  const f=unwrap(await lifecycle.recordFeedback(chosen,b,'actual frozen future model decision; isolated rollback witness'));
  assert.equal(unwrap(await lifecycle.recordFeedback(chosen,b,'actual frozen future model decision; isolated rollback witness')),f);
  assert.equal((await lifecycle.recordFeedback(initial,b,'wrong active version')).status,'REJECT');
  const deniedRollback=await lifecycle.rollback(chosen,f,()=>ok({validationRef:dig({baseline,f})}),()=>false);assert.equal(deniedRollback.status,'REJECT');
  const rolled=unwrap(await lifecycle.rollback(chosen,f,(asset,observed)=>asset.revision==='old-24'&&dig(asset.content)===dig(content('old'))&&observed.content.observation.runRef===b.runRef?ok({validationRef:dig({baseline,f})}):reject('ROLLBACK_INVALID'),ref=>ref===baseline));
  assert.equal(rolled.activeRef,baseline);
  const after=await lifecycle.consume(rolled,v,execute,verify);assert(after.entered);assert.notEqual(after.runRef,a.runRef);assert.deepEqual(unwrap(after.outcome),unwrap(a.outcome));
  const actualFeedback=await feedback.read(f);assert.equal(actualFeedback.content.observation.runRef,b.runRef);
  return {kind,scope,positive,metrics,improved,gain,loss,baseline,candidate:chosen.activeRef,prepared:prepared.sourceRef,feedbackRef:f,feedbackRun:b.runRef,rollback:rolled.activeRef,reconsumeRun:after.runRef,oldRun:a.runRef,example:{row:rows[i],old:unwrap(a.outcome),candidate:unwrap(b.outcome),rollback:unwrap(after.outcome)},negative:{bad:bad.status,unauthorized:denied.status,wrongVersion:'REJECT',deniedRollback:deniedRollback.status},rows,externalEffects:0};
 }finally{await rm(dir,{recursive:true,force:true});}
}
const results=[await run('growth','temporal-risk'),await run('repair','tabular-risk')];
const result={status:results.every(r=>r.positive)?'TWO_POSITIVE_SCOPED_DM1_EVOLUTION_WITNESSES':'SCOPED_EVOLUTION_HOLD_NEGATIVE_FUTURE',evalHash,results,futureEvaluated:80,actualNativeModelCalls:162,qualification:false,release:false};
writeFileSync(output,JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify({status:result.status,results:results.map(r=>({kind:r.kind,scope:r.scope,positive:r.positive,metrics:r.metrics,gain:r.gain,loss:r.loss,improved:r.improved,negative:r.negative}))}));
