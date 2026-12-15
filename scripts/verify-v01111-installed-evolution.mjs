/** Exact committed public research fixtures, consumed only by independently installed packages. */
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {mkdirSync,readFileSync,writeFileSync} from 'node:fs';
import {dirname,join} from 'node:path';

const m01='docs/product/v0.11.11/m01/';
const m02='docs/product/v0.11.11/m02/';
const m04='docs/product/v0.11.11/m04/';
const m05='docs/product/v0.11.11/m05/';
const evolution='examples/evolution/v01111/';
const historical='examples/evolution/decision-model/';
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');

export function verifyV01111InstalledEvolution({root,combined,node,run,packages}){
  const git=(args)=>{const r=spawnSync('git',args,{cwd:root,env:{...process.env,GIT_NO_LAZY_FETCH:'1'},encoding:null,timeout:45000,maxBuffer:16*1024*1024,windowsHide:true});assert.equal(r.status,0,'V01111_EXACT_TREE_READ_FAILED '+args.at(-1));return r.stdout;};
  const head=git(['rev-parse','HEAD']).toString('utf8').trim();
  if(process.env.CI_COMMIT_SHA)assert.equal(head,process.env.CI_COMMIT_SHA);
  // Byte-exact narrow fixture mirror is checked out under scripts/ by the clone.
  // Verify its original blob identity from the tested commit's tree metadata.
  // Do not fetch missing fixture payloads from the remote inside the consumer.
  const bundle=JSON.parse(readFileSync(join(root,'scripts/v01111-ci-input-bundle.json'),'utf8'));
  assert.equal(bundle.schema,'dh-v01111-exact-ci-input-bundle/v1');
  const paths=Object.keys(bundle.files).sort();
  assert(paths.length>0&&paths.length<=48);
  const tree=git(['ls-tree','-r','-z',head,'--',...paths]).toString('utf8').split('\0').filter(Boolean);
  const blobs=new Map(tree.map(line=>{const [meta,path]=line.split('\t');const [mode,type,blob]=meta.split(' ');assert.equal(mode,'100644');assert.equal(type,'blob');return [path,blob];}));
  assert.equal(blobs.size,paths.length);
  const used=new Set();
  const read=path=>{
    assert(/^[A-Za-z0-9._/-]+$/u.test(path)&&!path.split('/').includes('..')&&!path.startsWith('/'));
    assert([m01,m02,m04,m05,'docs/product/v0.11.11/m03/growth/','docs/product/v0.11.11/m03/repair/',evolution,historical+'r4-small-dm1/',historical+'r55-catalog/',historical+'r53-modern-dm2/',historical+'r52-dm2-compact/','examples/native-domain-app/combined/'].some(prefix=>path.startsWith(prefix)),'V01111_INPUT_SCOPE');
    const entry=bundle.files[path];
    assert(entry&&Object.hasOwn(bundle.files,path),'V01111_BUNDLE_MISSING '+path);
    const bytes=Buffer.from(entry.base64,'base64');
    assert(bytes.length===entry.bytes&&bytes.length<1024*1024&&sha(bytes)===entry.sha256,'V01111_BUNDLE_DIGEST '+path);
    const blob=createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex');
    assert(blob===entry.blob&&blob===blobs.get(path),'V01111_BUNDLE_TREE_MISMATCH '+path);
    used.add(path);
    return bytes;
  };
  const json=p=>JSON.parse(read(p));
  const copy=(path,dst,expected)=>{const bytes=read(path);if(expected)assert.equal(sha(bytes),expected,'V01111_INPUT_DIGEST '+path);mkdirSync(dirname(dst),{recursive:true});writeFileSync(dst,bytes);return sha(bytes);};
  const config=json(m05+'ci-inputs.json');
  assert.equal(config.version,'0.11.11');
  assert.equal(Object.keys(packages).length,13);
  assert(Object.values(packages).every(x=>x.version===config.version));
  const previous=read(m04+'pins.json');
  assert.equal(sha(previous),config.historicalM04PinsSha256);
  const effective=JSON.parse(previous);
  effective.sourceHead=head;
  for(const [path,fix] of Object.entries(config.pinCorrections)){
    assert.equal(effective.files[path],fix.before);
    assert.equal(sha(read(path)),fix.after);
    effective.files[path]=fix.after;
  }
  const runJson=(step,dir,script,args=[])=>JSON.parse(run(step,node,[...args,join(dir,script)],dir).trim());
  // M01: real learned direct/feedback path, compatible capability replacement, and actual local guards.
  const modelDir=join(combined,'v01111-model');
  const direct=m01+'direct-feedback-technical/',replacement=m01+'capability-replacement/',negative=m01+'managed-consumer/negative-witnesses/';
  const d=json(direct+'receipt.json'),p=json(replacement+'receipt.json'),n=json(negative+'receipt.json');
  for(const [name,source,dest,expected] of [
    ['policy.json',direct,'direct-policy.json',d.files['policy.json']],
    ['direct-runner.mjs',direct,'direct-runner.mjs',d.files['direct-runner.mjs']],
    ['direct-smoke.mjs',direct,'direct-smoke.mjs',d.files['direct-smoke.mjs']],
    ['policy-v2.json',replacement,'policy-v2.json',p.files['policy-v2.json']],
    ['replacement-runner.mjs',replacement,'replacement-runner.mjs',p.files['replacement-runner.mjs']],
    ['replacement-smoke.mjs',replacement,'replacement-smoke.mjs',p.files['replacement-smoke.mjs']],
    ['m01-model-runner.mjs',negative,'m01-model-runner.mjs',n.codeSha256.runner],
    ['m01-slow-runner.mjs',negative,'m01-slow-runner.mjs',n.codeSha256.slowFixture],
    ['m01-negative.mjs',negative,'m01-negative.mjs',n.codeSha256.probe],
    ['linear.json',historical+'r4-small-dm1/','linear.json',n.modelSha256.linear],
    ['mlp32.json',historical+'r4-small-dm1/','mlp32.json',n.modelSha256.mlp32]
  ]){assert(/^[a-f0-9]{64}$/u.test(expected));copy(source+name,join(modelDir,dest),expected);}
  const directResult=runJson('V01111_DM1_DIRECT',modelDir,'direct-smoke.mjs');
  assert.equal(directResult.status,'ACTUAL_PACKED_DM1_B_DIRECT_AND_FEEDBACK_TECHNICAL_PASS');
  const replaceResult=runJson('V01111_DM1_REPLACEMENT',modelDir,'replacement-smoke.mjs');
  assert.equal(replaceResult.status,'ACTUAL_FULL_CAPABILITY_REPLACEMENT_AND_ROLE_COMPOSITION_TECHNICAL_PASS');
  const neg=runJson('V01111_DM1_NEGATIVE',modelDir,'m01-negative.mjs');
  assert.equal(neg.status,'ACTUAL_NEGATIVE_AND_REPLACEMENT_TECHNICAL_PASS');
  assert.equal(neg.negativeNodeCalls,0);
  // M02: actual integrated public Rule/Knowledge/Evaluation/CLI/Memory/asset lifecycle.
  const technical=join(combined,'v01111-lifecycle');
  for(const [path,dst] of [
    [evolution+'shared/lifecycle.mjs','lifecycle.mjs'],
    [evolution+'adapters/evidence-tools.mjs','evidence-tools.mjs'],
    [evolution+'adapters/external-port.mjs','external-port.mjs'],
    [evolution+'adapters/feedback-memory.mjs','memory-adapter.mjs'],
    [m02+'integration/integration-provider.mjs','integration-provider.mjs'],
    [m02+'integration/integration-smoke.mjs','integration-smoke.mjs']
  ])copy(path,join(technical,dst),effective.files[path]);
  const lifecycle=runJson('V01111_EVOLUTION_LIFECYCLE',technical,'integration-smoke.mjs');
  assert.equal(lifecycle.status,'ACTUAL_CUMULATIVE_TECHNICAL_INTEGRATION_PASS');
  // M04: all exact frozen future episodes through actual selected assets and rollback.
  const business=join(combined,'v01111-catalog');
  for(const [path,expected] of Object.entries(effective.files)){assert(/^[a-f0-9]{64}$/u.test(expected));copy(path,join(business,path),expected);}
  const effectivePath=join(business,m04+'pins.json');mkdirSync(dirname(effectivePath),{recursive:true});const effectiveBytes=Buffer.from(JSON.stringify(effective,null,2)+'\n');writeFileSync(effectivePath,effectiveBytes);
  for(const name of ['domain-consumers.mjs','actual-evolution-smoke.mjs'])copy(evolution+'integration/'+name,join(business,evolution+'integration/'+name));
  const future=runJson('V01111_CATALOG_FUTURE',business,evolution+'integration/actual-evolution-smoke.mjs',['--experimental-transform-types']);
  assert.equal(future.status,'ACTUAL_CATALOG_EVOLUTION_TWO_STARTS_FUTURE_FEEDBACK_ROLLBACK_PASS');
  assert.equal(future.sourceHead,head);
  assert.deepEqual(future.scopes.map(s=>[s.scope,s.metrics.incumbent,s.metrics.candidate,s.metrics.loss]),[['growth',0,4,0],['repair',2,4,0]]);
  assert(future.scopes.every(s=>s.rolled.activeRef===s.baseline&&s.negative.badCandidate==='REJECT'&&s.feedback.dedup&&s.feedback.memory.records===1));
  assert.deepEqual([...used].sort(),paths,'V01111_BUNDLE_UNUSED_INPUT');
  return {status:'V01111_INSTALLED_EVOLUTION_PASS_SCOPED',head,version:config.version,exactEffectivePinsSha256:sha(effectiveBytes),exactBundleInputs:paths.length,modelDirect:true,modelReplacement:true,modelNegatives:true,ordinaryLifecycle:true,catalogFuture:future.scopes.map(s=>({scope:s.scope,metrics:s.metrics,feedbackRestored:s.feedback.memory.records,rollback:true})),sameAuthorNonBlind:true,externalProviderQualification:false,modelQualification:false,release:false};
}
