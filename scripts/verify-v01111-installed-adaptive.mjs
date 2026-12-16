/** R3: byte-exact public witnesses in an isolated installed consumer, never workspace model code. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdirSync,readFileSync,writeFileSync,realpathSync} from 'node:fs';
import {dirname,join,relative,sep} from 'node:path';
import {spawnSync} from 'node:child_process';

const base='examples/evolution/v01111/',a=base+'dm1/adaptive/',d='docs/product/v0.11.11/r3/';
const sha=b=>createHash('sha256').update(b).digest('hex');
const files=[
 ...['manifest.json',...Array.from({length:11},(_,i)=>'weights-'+String(i+1).padStart(2,'0')+'.b64')].map(x=>base+'dm1/pool/'+x),
 ...['composition/generator.mjs','composition/freeze.json','composition/verify.mjs','derivation/derive.mjs','derivation/trainer.mjs','derivation/freeze.json','derivation/registry.json','derivation/assets/r3-tabular-risk-linear-3f69953f7412040a.json','derivation/assets/r3-temporal-risk-tree-f360ef300f598666.json','evolution/diagnose.mjs','evolution/verify.mjs','validation/repair-confirmation.mjs','validation/repair-freeze.json'].map(x=>a+x),
 base+'shared/lifecycle.mjs',d+'ac02/acceptance.json',d+'ac04/initial-result.json'
];
export function verifyV01111InstalledAdaptive({root,combined,node,run}){
 const sdk='@kaicreator/domain-harness',model='@kaicreator/dh-ext-model';
 const consumer=realpathSync(combined),workspace=realpathSync(root);
 assert(!consumer.startsWith(workspace+sep)&&consumer!==workspace,'R3_NOT_EXTERNAL_CONSUMER');
 for(const name of [sdk,model,'@kaicreator/dh-ext-data','@kaicreator/dh-ext-asset','@kaicreator/dh-ext-evidence']){
  const path=realpathSync(join(consumer,'node_modules',name));
  assert(path.startsWith(consumer+sep+'node_modules'+sep),'R3_WORKSPACE_LINK');
  assert.equal(JSON.parse(readFileSync(join(path,'package.json'),'utf8')).version,'0.11.11');
 }
 const git=(args)=>{const r=spawnSync('git',args,{cwd:root,env:{...process.env,GIT_NO_LAZY_FETCH:'1'},encoding:'utf8',timeout:10000,maxBuffer:1048576});assert.equal(r.status,0);return r.stdout;};
 const head=git(['rev-parse','HEAD']).trim();if(process.env.CI_COMMIT_SHA)assert.equal(head,process.env.CI_COMMIT_SHA);
 const entries=git(['ls-tree','-r','-z',head,'--',...files]).split('\0').filter(Boolean);
 const blobs=new Map(entries.map(x=>{const [meta,path]=x.split('\t'),[mode,type,blob]=meta.split(' ');assert.equal(mode,'100644');assert.equal(type,'blob');return [path,blob];}));
 assert.equal(blobs.size,files.length);
 const mirror=join(consumer,'v01111-adaptive');mkdirSync(mirror);
 const digests={};
 for(const path of files){
  const b=readFileSync(join(root,path));assert(b.length>0&&b.length<1024*1024);
  assert.equal(createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'),blobs.get(path),'R3_EXACT_BLOB '+path);
  const dest=join(mirror,path);mkdirSync(dirname(dest),{recursive:true});writeFileSync(dest,b,{flag:'wx'});digests[path]=sha(b);
 }
 // Original example bytes include self-hashes. A minimal forwarding module preserves those bytes;
 // it has no implementation, and resolves only through the external installed package root.
 const bridge=join(mirror,'packages/ext-model/dist/index.js');
 mkdirSync(dirname(bridge),{recursive:true});writeFileSync(bridge,"export * from '@kaicreator/dh-ext-model';\n",{flag:'wx'});
 const runJson=(step,path,args=[])=>JSON.parse(run(step,node,[join(mirror,path),...args],mirror).trim());
 const comp=runJson('V01111_R3_COMPOSITION',a+'composition/verify.mjs');
 assert.equal(comp.status,'AC01_ACTUAL_ADAPTIVE_COMPOSITION_PASS');
 assert.equal(comp.scopes.length,2);
 assert(comp.scopes.every(s=>s.development.composition.modelCalls===40&&s.development.selected.optimal===20&&s.development.selected.modelCalls===0&&s.secondFallback.trace.modelCalls===1));
 assert.equal(comp.cartAbstain.trace.fallbackReason,'abstain');
 assert.equal(comp.cartAbstain.action,'read-b');
 // Seed only the exact completed fit artifacts and receipts. The external runner revalidates
 // the content-addressed cache and executes actual native decisions, not new successful fits.
 const receipt=JSON.parse(readFileSync(join(mirror,d+'ac02/acceptance.json'),'utf8')),reg=JSON.parse(readFileSync(join(mirror,a+'derivation/registry.json'),'utf8'));
 assert.equal(reg.totalAvailableAssets,60);assert.equal(reg.originalUnrecoveredHold,2);assert.equal(reg.activeSelectionChanged,false);assert.equal(reg.entries.length,2);
 const cache=join(mirror,'completed-fits');mkdirSync(cache);
 for(const item of receipt.result.results){
  const e=reg.entries.find(x=>x.identity.id===item.identity.id);
  assert(e&&e.fitKey===item.fitKey&&e.identity.artifactSha256===item.identity.artifactSha256);
  assert(/^[a-f0-9]{64}$/.test(item.fitKey));
  const source=join(mirror,a+'derivation',e.artifact);assert(!relative(join(mirror,a+'derivation/assets'),source).startsWith('..'));
  const bytes=readFileSync(source);assert.equal(sha(bytes),e.identity.artifactSha256);
  const dir=join(cache,item.fitKey);mkdirSync(dir);writeFileSync(join(dir,'model.json'),bytes,{flag:'wx'});writeFileSync(join(dir,'fit.json'),JSON.stringify(item.fit),{flag:'wx'});
 }
 const derivation=runJson('V01111_R3_DERIVATION',a+'derivation/derive.mjs',[cache]);
 assert.equal(derivation.status,'AC02_ACTUAL_EXTERNAL_DERIVATION_PASS');assert.equal(derivation.results.length,2);
 for(const r of derivation.results){assert(r.resumed&&r.admitted&&r.derived===0&&r.optimal[1]===40&&r.gain>0&&r.negatives.incumbentUnchanged&&r.negatives.failedTrainer==='NO_ARTIFACT');assert(reg.entries.some(e=>e.identity.artifactSha256===r.identity.artifactSha256));}
 const evolution=runJson('V01111_R3_EVOLUTION',a+'evolution/verify.mjs');
 assert.equal(evolution.status,'AC03_ACTUAL_FEEDBACK_EVOLUTION_PASS');assert.equal(evolution.scopes.length,2);
 assert(evolution.scopes.every(s=>s.actualModels===163&&s.cacheReused&&s.inflight.selectionUnchanged&&s.metrics.derived.optimal===40&&s.baseline===s.rollback&&s.baseline!==s.selected&&s.futureRead===false&&s.productionAdopted===false));
 const confirmation=runJson('V01111_R3_REPAIR',a+'validation/repair-confirmation.mjs',[join(mirror,'repair-replay.json')]);
 assert.equal(confirmation.status,'AC04_REPAIR_CONFIRMATION_PASS');assert.equal(confirmation.metrics.old.optimal,71);assert.equal(confirmation.metrics.next.optimal,80);assert.equal(confirmation.actualModelCalls,240);
 const r=JSON.parse(readFileSync(join(mirror,d+'ac04/initial-result.json'),'utf8'));
 assert.equal(r.status,'AC04_SCOPED_FUTURE_HOLD');assert.equal(r.actualModelCalls,2136);assert(r.results.every(s=>s.future.choices.all.dm0===40&&s.future.arms.all.optimal===40));
 const result={status:'V01111_R3_INSTALLED_ADAPTIVE_PASS',head,exactInputs:files.length,inputDigests:digests,derivedAssets:derivation.results.map(r=>({identity:r.identity,cacheReused:r.resumed,actualDevelopmentOptimal:r.optimal[1]})),composition:{scopes:2,comparisonModelCalls:comp.scopes.reduce((n,s)=>n+Object.values(s.calibration).reduce((x,y)=>x+y.modelCalls,0)+Object.values(s.development).reduce((x,y)=>x+y.modelCalls,0),0),actualCartAbstention:true},evolution:{scopes:2,actualModelCalls:326,rollback:2,oldInFlightPreserved:2},repair:{actualModelCalls:240,old:71,derived:80,cases:80},initialFiveScopeHoldRetained:true,successfulNewFits:0,qualification:false,release:false};
 assert.equal(result.composition.comparisonModelCalls,360);
 return result;
}
