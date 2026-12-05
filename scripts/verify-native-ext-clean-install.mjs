/** 仅使用仓外 npm 安装的 SDK/Ext 包根，验证可选独立性及实际领域组合；不调用商用模型。 */
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {cpSync,existsSync,mkdirSync,mkdtempSync,readFileSync,realpathSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const root=resolve(dirname(fileURLToPath(import.meta.url)),'..');
const work=mkdtempSync(join(tmpdir(),'dh-ext-installed-'));
const packs=join(work,'packs');
const npmCli=[process.env.npm_execpath,resolve(dirname(process.execPath),'node_modules/npm/bin/npm-cli.js'),resolve(dirname(process.execPath),'../lib/node_modules/npm/bin/npm-cli.js')].find(v=>v&&existsSync(v));
const node=process.env.DH_NATIVE_CONSUMER_NODE?resolve(process.env.DH_NATIVE_CONSUMER_NODE):process.execPath;
const consumerNpm=process.env.DH_NATIVE_CONSUMER_NPM_CLI||(node===process.execPath?npmCli:undefined);
assert.ok(npmCli&&consumerNpm&&existsSync(node)&&existsSync(consumerNpm),'EXT_CONSUMER_RUNTIME_REQUIRED');
const env={...process.env,npm_config_ignore_scripts:'true'};
delete env.NODE_PATH;delete env.NODE_OPTIONS;
if(process.env.DH_NATIVE_NPM_REGISTRY)env.npm_config_registry=process.env.DH_NATIVE_NPM_REGISTRY;
const run=(step,exe,args,cwd)=>{
  const r=spawnSync(exe,args,{cwd,env,encoding:'utf8',timeout:150000,maxBuffer:16*1024*1024,windowsHide:true});
  if(r.status!==0||r.error){
    if(['TYPECHECK','BUSINESS','SOLVER','PROFESSIONAL','EVOLUTION','MAINTENANCE','PROFESSIONAL_ML','EXPANSION'].includes(step))console.error(((r.stdout??'')+'\n'+(r.stderr??'')).replaceAll(cwd,'<consumer>').replaceAll(root,'<workspace>').split(/\r?\n/u).filter(x=>/error TS\d{4}:|Error:|AssertionError|ERR_MODULE_NOT_FOUND/u.test(x)).slice(0,15).join('\n'));
    throw Error('EXT_CONSUMER_'+step+'_FAILED exit='+r.status+' spawnCode='+(r.error?.code??'NONE'));
  }
  return r.stdout;
};
const sdk='@kaicreator/domain-harness',solver='@kaicreator/dh-ext-solver',data='@kaicreator/dh-ext-data',model='@kaicreator/dh-ext-model';
const network='@kaicreator/dh-ext-network',text='@kaicreator/dh-ext-text',knowledge='@kaicreator/dh-ext-knowledge',asset='@kaicreator/dh-ext-asset',evidence='@kaicreator/dh-ext-evidence';
const rule='@kaicreator/dh-ext-rule',evaluation='@kaicreator/dh-ext-evaluation',media='@kaicreator/dh-ext-media',document='@kaicreator/dh-ext-document';
const names=[sdk,solver,data,model,network,text,knowledge,asset,evidence,rule,evaluation,media,document];
const sourceDirs=['domain-harness','ext-solver','ext-data','ext-model','ext-network','ext-text','ext-knowledge','ext-asset','ext-evidence','ext-rule','ext-evaluation','ext-media','ext-document'];
const dependencies={[sdk]:['@photostructure/sqlite','xstate','yaml'],[solver]:[sdk],[data]:[],[model]:[sdk],[network]:[],[text]:[],[knowledge]:[],[asset]:[sdk,data],[evidence]:[sdk,data],[rule]:[],[evaluation]:[],[media]:[sdk],[document]:[sdk]};
const manifest={};
const supplied=process.env.DH_FINAL_PACK_DIR;
const pinned=supplied?JSON.parse(readFileSync(join(supplied,'pack-set.json'),'utf8')):undefined;
if(pinned)assert.deepEqual(pinned.packages.map(v=>v.name),names);
mkdirSync(packs);
try{
  const runtime=JSON.parse(run('RUNTIME',node,['--input-type=module','-e','console.log(JSON.stringify({node:process.versions.node,platform:process.platform,arch:process.arch}))'],work));
  const [major,minor]=runtime.node.split('.').map(Number);
  assert.ok(major>22||major===22&&minor>=12);
  for(const [i,name] of names.entries()){
    const dir=join(root,'packages',sourceDirs[i]);
    assert.ok(existsSync(join(dir,'dist/index.js')));
    const pin=pinned?.packages[i];
    const details=pin?JSON.parse(readFileSync(join(supplied,sourceDirs[i]+'.pack.json'),'utf8'))[0]:
      JSON.parse(run('PACK',process.execPath,[npmCli,'pack',dir,'--ignore-scripts','--json','--pack-destination',packs],root))[0];
    const file=join(pin?supplied:packs,details.filename),bytes=readFileSync(file);
    if(pin){
      assert.equal(pin.filename,details.filename);assert.equal(pin.version,details.version);assert.equal(pin.integrity,details.integrity);
      assert.equal(pin.sha256,createHash('sha256').update(bytes).digest('hex'));
    }
    assert.equal(details.name,name);
    assert.equal(details.integrity,'sha512-'+createHash('sha512').update(bytes).digest('base64'));
    assert.ok(details.files.some(x=>x.path==='dist/index.d.ts'));
    if(name===sdk)assert.deepEqual(details.bundled,['xstate']);
    if(name===model)assert.ok(details.files.some(x=>x.path==='python/knn.py'));
    const sha256=createHash('sha256').update(bytes).digest('hex');
    const uniqueFile=join(packs,sha256.slice(0,16)+'-'+details.filename);
    cpSync(file,uniqueFile);
    manifest[name]={file:uniqueFile,version:details.version,sha256,integrity:details.integrity};
  }
  function install(label,selected){
    const dir=join(work,label);mkdirSync(dir);
    writeFileSync(join(dir,'package.json'),JSON.stringify({name:'dh-'+label,version:'1.0.0',private:true,type:'module',
      dependencies:Object.fromEntries(selected.map(n=>[n,'file:'+manifest[n].file]))},null,2));
    run('LOCK',node,[consumerNpm,'install','--package-lock-only','--ignore-scripts','--no-audit','--no-fund'],dir);
    run('CI',node,[consumerNpm,'ci','--ignore-scripts','--no-audit','--no-fund'],dir);
    const installedLock=JSON.parse(readFileSync(join(dir,'package-lock.json'),'utf8'));
    for(const name of selected)assert.equal(installedLock.packages['node_modules/'+name].integrity,manifest[name].integrity,'EXT_INSTALLED_INTEGRITY '+name);
    run('TREE',node,[consumerNpm,'ls','--all'],dir);
    for(const name of names){
      const path=join(dir,'node_modules',name);
      assert.equal(existsSync(path),selected.includes(name),'EXT_UNEXPECTED_PACKAGE '+name);
      if(!selected.includes(name))continue;
      assert.ok(!realpathSync(path).startsWith(root),'EXT_WORKSPACE_LINK');
      const pkg=JSON.parse(readFileSync(join(path,'package.json'),'utf8'));
      assert.deepEqual(Object.keys(pkg.exports),['.']);
      assert.deepEqual(Object.keys(pkg.dependencies??{}).sort(),[...dependencies[name]].sort());
      assert.equal(pkg.engines.node,'>=22.12.0');
      assert.equal(pkg.version,manifest[name].version);
    }
    return dir;
  }
  const dataDir=install('data-only',[data]);
  assert.equal(run('DATA_ONLY',node,['--input-type=module','-e',`import assert from 'node:assert/strict';import {contentFingerprint} from '${data}';assert.equal(contentFingerprint({a:1}).length,64);console.log('DATA_ONLY_PASS')`],dataDir).trim(),'DATA_ONLY_PASS');
  const solverDir=install('solver-only',[sdk,solver]);
  assert.equal(run('SOLVER_ONLY',node,['--input-type=module','-e',`import assert from 'node:assert/strict';import {solveResourceSchedule} from '${solver}';const r=solveResourceSchedule({tasks:[{id:'a',machine:'m',duration:2,after:[]}],horizon:4,closed:{}},{maxNodes:100,timeoutMs:1000});assert.equal(r.status,'COMPLETE');assert.equal(r.value.makespan,2);console.log('SOLVER_ONLY_PASS')`],solverDir).trim(),'SOLVER_ONLY_PASS');
  const modelDir=install('model-only',[sdk,model]);
  assert.equal(run('MODEL_ONLY',node,['--input-type=module','-e',`import assert from 'node:assert/strict';import {CliDecisionAdapter,HttpEmbeddingDecisionAdapter,CliKnnRegressor,cosineSimilarity} from '${model}';assert.equal(typeof CliDecisionAdapter,'function');assert.equal(typeof HttpEmbeddingDecisionAdapter,'function');assert.equal(typeof CliKnnRegressor,'function');assert.equal(cosineSimilarity([1,0],[0,1]),0);console.log('MODEL_ONLY_PASS')`],modelDir).trim(),'MODEL_ONLY_PASS');
  const lightweight=install('lightweight',[network,text,knowledge]);
  assert.equal(run('LIGHTWEIGHT',node,['--input-type=module','-e',`import {TcpElement,UdpElement} from '${network}';import {chunkText} from '${text}';import {fuseRankings} from '${knowledge}';if(typeof TcpElement!=='function'||typeof UdpElement!=='function'||chunkText('abc',2).length!==2||fuseRankings([{ids:['a']}],1)[0].id!=='a')throw Error('EXT_LIGHTWEIGHT');console.log('LIGHTWEIGHT_PASS')`],lightweight).trim(),'LIGHTWEIGHT_PASS');
  install('asset-only',[sdk,data,asset]);
  install('evidence-only',[sdk,data,evidence]);
  install('rule-only',[rule]);
  install('evaluation-only',[evaluation]);
  install('media-only',[sdk,media]);
  install('document-only',[sdk,document]);
  const combined=install('combined',names);
  cpSync(join(root,'scripts/tests/ext-expansion.test.mjs'),join(combined,'ext-expansion.test.mjs'));
  mkdirSync(join(combined,'fixtures'),{recursive:true});
  cpSync(join(root,'scripts/tests/fixtures/ext-embedding-actual.json'),join(combined,'fixtures/ext-embedding-actual.json'));
  cpSync(join(root,'scripts/tests/ext-professional.test.mjs'),join(combined,'ext-professional.test.mjs'));
  cpSync(join(root,'scripts/tests/ext-composition.test.mjs'),join(combined,'ext-composition.test.mjs'));
  const expansion=run('EXPANSION',node,['--test',join(combined,'ext-expansion.test.mjs'),join(combined,'ext-professional.test.mjs'),join(combined,'ext-composition.test.mjs')],combined);
  assert.match(expansion,/dependency graph layers, critical path and actual constrained scheduling/u);
  const count=(key)=>Number(expansion.match(new RegExp('^# '+key+' (\\d+)
  assert.match(expansion,/actual TCP device byte stream/u);assert.match(expansion,/real loopback websocket client text and binary message exchange/u);
  // 用已安装包解析类型与真实业务模块；编译工具来自开发环境，但执行只使用仓外安装包。
  const source=join(combined,'src','examples'),target=join(combined,'dist','examples');
  for(const folder of ['native-domain-app/combined','native-domain-app/action','qualification/workshop','qualification/source-evidence','qualification/typed-decision','qualification/evolution','native-domain-app/maintenance','qualification/procurement-witness']){
    cpSync(join(root,'examples',folder),join(source,folder),{recursive:true});
  }
  const entries=['native-domain-app/action/host.ts','native-domain-app/maintenance/verify.ts','qualification/workshop/verify-ml.ts','qualification/source-evidence/verify.ts','qualification/workshop/verify-ext-solver.ts','qualification/workshop/verify-professional-archive.ts','qualification/evolution/verify-evolution-archive.ts','qualification/evolution/verify-remediation-archive.ts'];
  writeFileSync(join(combined,'tsconfig.json'),JSON.stringify({compilerOptions:{target:'ES2022',module:'NodeNext',moduleResolution:'NodeNext',strict:true,exactOptionalPropertyTypes:true,noUncheckedIndexedAccess:true,skipLibCheck:true,
    types:['node'],typeRoots:[join(root,'node_modules/@types')],rootDir:'src',outDir:'dist'},files:entries.map(v=>'src/examples/'+v)},null,2));
  run('TYPECHECK',process.execPath,[join(root,'node_modules/typescript/bin/tsc'),'--pretty','false','-p',join(combined,'tsconfig.json')],combined);
  for(const folder of ['qualification/workshop','qualification/typed-decision','qualification/evolution']){
    const input=join(source,folder,'evidence');if(existsSync(input))cpSync(input,join(target,folder,'evidence'),{recursive:true});
  }
  cpSync(join(source,'qualification/workshop/solver.py'),join(target,'qualification/workshop/solver.py'));
  const business=run('BUSINESS',node,[join(target,'qualification/source-evidence/verify.js')],combined);
  assert.match(business,/TWO_DOMAIN_NATIVE_FEEDBACK_PASS_SCOPED/u);assert.match(business,/SOURCE_EVIDENCE_PASS_SCOPED/u);
  assert.match(run('SOLVER',node,[join(target,'qualification/workshop/verify-ext-solver.js')],combined),/WORKSHOP_EXT_PASS/u);
  assert.match(run('PROFESSIONAL',node,[join(target,'qualification/workshop/verify-professional-archive.js')],combined),/PROFESSIONAL_ARCHIVE_CONSUMPTION_PASS_SCOPED/u);
  assert.match(run('EVOLUTION',node,[join(target,'qualification/evolution/verify-evolution-archive.js'),join(target,'qualification/evolution/evidence/live-evolution.json'),'0fe3df28562486f6cda561892c88e6a7c22e51218aa07f50aafa3477d9dafba6'],combined),/EVOLUTION_ARCHIVE_CONSUMPTION_PASS_SCOPED/u);
  assert.match(run('EVOLUTION',node,[join(target,'qualification/evolution/verify-remediation-archive.js')],combined),/T07_REMEDIATION_ARCHIVE_PASS_SCOPED/u);
  let maintenance='NOT_RUN_PYTHON_NOT_CONFIGURED',professionalML='NOT_RUN_PYTHON_NOT_CONFIGURED';
  if(process.env.DH_PYTHON){
    for(const scenario of ['baseline','revision','unknown','invalid','no-current'])assert.match(run('MAINTENANCE',node,[join(target,'native-domain-app/maintenance/verify.js'),'native',scenario],combined),/PASS_NESTED_MAINTENANCE/u);
    maintenance='PASS_SCOPED';
  }
  if(process.env.DH_ML_PYTHON){
    assert.match(run('PROFESSIONAL_ML',node,[join(target,'qualification/workshop/verify-ml.js')],combined),/WORKSHOP_PROFESSIONAL_ML_PASS_SCOPED/u);
    professionalML='PASS_SCOPED';
  }
  const result={status:'NATIVE_EXT_CLEAN_INSTALL_PASS_SCOPED',runtime,packages:Object.fromEntries(names.map(n=>[n,{version:manifest[n].version,sha256:manifest[n].sha256}])),
    independentData:true,independentSolver:true,independentModel:true,independentLightweight:true,independentAsset:true,independentEvidence:true,independentRule:true,independentEvaluation:true,independentMedia:true,independentDocument:true,expansionTests:true,expansionCounts,combinedBusiness:true,installedTypecheck:true,professionalEvidenceReplay:true,evolutionEvidenceReplay:true,maintenance,professionalML,liveModelCalls:0};
  if(process.env.DH_EXT_INSTALL_EVIDENCE_OUT)writeFileSync(process.env.DH_EXT_INSTALL_EVIDENCE_OUT,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify(result));
}finally{
  if(process.env.DH_EXT_KEEP_EVIDENCE==='1')console.error('EXT_EVIDENCE_DIR='+work);
  else rmSync(work,{recursive:true,force:true});
}
,'m'))?.[1]);
  const expansionCounts={tests:count('tests'),pass:count('pass'),fail:count('fail'),skipped:count('skipped')};
  assert.equal(expansionCounts.tests,19);assert.equal(expansionCounts.fail,0);assert.equal(expansionCounts.pass+expansionCounts.skipped,19);
  const expectedSkips=Number(!env.DH_EXT_DOCUMENT_PYTHON)+Number(!env.DH_EXT_FFMPEG||!env.DH_EXT_FFPROBE)+Number(!env.DH_EXT_DOCUMENT_PYTHON||env.DH_EXT_PDF_TEST!=='1');
  assert.equal(expansionCounts.skipped,expectedSkips);
  assert.match(expansion,/actual TCP device byte stream/u);assert.match(expansion,/real loopback websocket client text and binary message exchange/u);
  // 用已安装包解析类型与真实业务模块；编译工具来自开发环境，但执行只使用仓外安装包。
  const source=join(combined,'src','examples'),target=join(combined,'dist','examples');
  for(const folder of ['native-domain-app/combined','native-domain-app/action','qualification/workshop','qualification/source-evidence','qualification/typed-decision','qualification/evolution','native-domain-app/maintenance','qualification/procurement-witness']){
    cpSync(join(root,'examples',folder),join(source,folder),{recursive:true});
  }
  const entries=['native-domain-app/action/host.ts','native-domain-app/maintenance/verify.ts','qualification/workshop/verify-ml.ts','qualification/source-evidence/verify.ts','qualification/workshop/verify-ext-solver.ts','qualification/workshop/verify-professional-archive.ts','qualification/evolution/verify-evolution-archive.ts','qualification/evolution/verify-remediation-archive.ts'];
  writeFileSync(join(combined,'tsconfig.json'),JSON.stringify({compilerOptions:{target:'ES2022',module:'NodeNext',moduleResolution:'NodeNext',strict:true,exactOptionalPropertyTypes:true,noUncheckedIndexedAccess:true,skipLibCheck:true,
    types:['node'],typeRoots:[join(root,'node_modules/@types')],rootDir:'src',outDir:'dist'},files:entries.map(v=>'src/examples/'+v)},null,2));
  run('TYPECHECK',process.execPath,[join(root,'node_modules/typescript/bin/tsc'),'--pretty','false','-p',join(combined,'tsconfig.json')],combined);
  for(const folder of ['qualification/workshop','qualification/typed-decision','qualification/evolution']){
    const input=join(source,folder,'evidence');if(existsSync(input))cpSync(input,join(target,folder,'evidence'),{recursive:true});
  }
  cpSync(join(source,'qualification/workshop/solver.py'),join(target,'qualification/workshop/solver.py'));
  const business=run('BUSINESS',node,[join(target,'qualification/source-evidence/verify.js')],combined);
  assert.match(business,/TWO_DOMAIN_NATIVE_FEEDBACK_PASS_SCOPED/u);assert.match(business,/SOURCE_EVIDENCE_PASS_SCOPED/u);
  assert.match(run('SOLVER',node,[join(target,'qualification/workshop/verify-ext-solver.js')],combined),/WORKSHOP_EXT_PASS/u);
  assert.match(run('PROFESSIONAL',node,[join(target,'qualification/workshop/verify-professional-archive.js')],combined),/PROFESSIONAL_ARCHIVE_CONSUMPTION_PASS_SCOPED/u);
  assert.match(run('EVOLUTION',node,[join(target,'qualification/evolution/verify-evolution-archive.js'),join(target,'qualification/evolution/evidence/live-evolution.json'),'0fe3df28562486f6cda561892c88e6a7c22e51218aa07f50aafa3477d9dafba6'],combined),/EVOLUTION_ARCHIVE_CONSUMPTION_PASS_SCOPED/u);
  assert.match(run('EVOLUTION',node,[join(target,'qualification/evolution/verify-remediation-archive.js')],combined),/T07_REMEDIATION_ARCHIVE_PASS_SCOPED/u);
  let maintenance='NOT_RUN_PYTHON_NOT_CONFIGURED',professionalML='NOT_RUN_PYTHON_NOT_CONFIGURED';
  if(process.env.DH_PYTHON){
    for(const scenario of ['baseline','revision','unknown','invalid','no-current'])assert.match(run('MAINTENANCE',node,[join(target,'native-domain-app/maintenance/verify.js'),'native',scenario],combined),/PASS_NESTED_MAINTENANCE/u);
    maintenance='PASS_SCOPED';
  }
  if(process.env.DH_ML_PYTHON){
    assert.match(run('PROFESSIONAL_ML',node,[join(target,'qualification/workshop/verify-ml.js')],combined),/WORKSHOP_PROFESSIONAL_ML_PASS_SCOPED/u);
    professionalML='PASS_SCOPED';
  }
  const result={status:'NATIVE_EXT_CLEAN_INSTALL_PASS_SCOPED',runtime,packages:Object.fromEntries(names.map(n=>[n,{version:manifest[n].version,sha256:manifest[n].sha256}])),
    independentData:true,independentSolver:true,independentModel:true,independentLightweight:true,independentAsset:true,independentEvidence:true,independentRule:true,independentEvaluation:true,independentMedia:true,independentDocument:true,expansionTests:true,combinedBusiness:true,installedTypecheck:true,professionalEvidenceReplay:true,evolutionEvidenceReplay:true,maintenance,professionalML,liveModelCalls:0};
  if(process.env.DH_EXT_INSTALL_EVIDENCE_OUT)writeFileSync(process.env.DH_EXT_INSTALL_EVIDENCE_OUT,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify(result));
}finally{
  if(process.env.DH_EXT_KEEP_EVIDENCE==='1')console.error('EXT_EVIDENCE_DIR='+work);
  else rmSync(work,{recursive:true,force:true});
}
